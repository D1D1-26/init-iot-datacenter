'use strict'
/*
 * Broker MQTT INIT.
 *
 *   127.0.0.1:1883  tanpa TLS, hanya untuk proses di laptop ini (Laravel, simulator)
 *   0.0.0.0:8883    TLS-PSK untuk perangkat di jaringan (ESP32)
 *
 * Tiga lapis pengaman: (1) kunci PSK per node, (2) username + API key per node,
 * (3) hak akses topik: node hanya boleh menulis ke topiknya sendiri.
 *
 * Di cloud: MQTT_BIND menambah alamat jaringan privat, MQTT_BACKEND_NET mengizinkan Laravel dari subnet App Service.
 *
 * Jalankan: node --env-file=../web/.env server.js
 */
const net = require('node:net')
const tls = require('node:tls')
const crypto = require('node:crypto')
const { Pool } = require('pg')
const { Aedes } = require('aedes')

const env = process.env
const BACKEND_USER = env.MQTT_USERNAME || 'init-backend'
const BACKEND_PASS = env.MQTT_PASSWORD
if (!BACKEND_PASS) throw new Error('MQTT_PASSWORD belum ada di web/.env')

const PREFIX = 'init/nodes/'
const SECURITY_TOPIC = 'init/system/security'
const MAX_PAYLOAD = 64 * 1024
const MAX_FAILS = 5
const FAIL_WINDOW_MS = 60_000

const LOCAL_BIND = (env.MQTT_BIND || '127.0.0.1').split(',')
/** Subnet privat yang boleh masuk sebagai backend tanpa TLS, misalnya "10.60.1.0/26". Kosong = hanya komputer ini. */
const backendNet = new net.BlockList()
if (env.MQTT_BACKEND_NET) {
  const [address, prefix] = env.MQTT_BACKEND_NET.split('/')
  backendNet.addSubnet(address, Number(prefix))
}

const log = (...a) => console.log(new Date().toISOString().slice(11, 19), ...a)
const sha256 = (v) => crypto.createHash('sha256').update(v).digest('hex')
const same = (a, b) => crypto.timingSafeEqual(Buffer.from(sha256(a)), Buffer.from(sha256(b)))
const ipOf = (c) => (c?.conn?.remoteAddress || c?.conn?.initIp || '').replace('::ffff:', '')

const db = new Pool({
  host: env.DB_HOST,
  port: Number(env.DB_PORT || 5432),
  database: env.DB_DATABASE,
  user: env.DB_USERNAME,
  password: env.DB_PASSWORD,
  ssl: env.DB_SSLMODE === 'require' ? { rejectUnauthorized: true } : false,
  max: 2
})
db.on('error', (e) => log('database', e.message))

let broker
/** node_id -> sha256(api_key) dalam hex. Disegarkan tiap 5 detik supaya node baru langsung dikenal. */
let keys = new Map()

async function refreshKeys () {
  try {
    const { rows } = await db.query('select node_id, api_key_hash from nodes where is_active')
    keys = new Map(rows.map((r) => [r.node_id, r.api_key_hash]))
    // Kunci diganti atau node dinonaktifkan: putuskan koneksi lama
    for (const c of Object.values(broker.clients)) {
      if (c.initUser && c.initUser !== BACKEND_USER && keys.get(c.initUser) !== c.initHash) c.close()
    }
  } catch (e) {
    log('database', e.message)
  }
}

function security (type, client, detail, topic = null, username = client?.initUser ?? null) {
  const event = { type, ip: ipOf(client), client_id: client?.id ?? null, username, topic, detail, at: new Date().toISOString() }
  log('[KEAMANAN]', type, event.ip, username ?? '-', topic ?? '', detail)
  broker.publish({ topic: SECURITY_TOPIC, payload: Buffer.from(JSON.stringify(event)), qos: 1, retain: false }, () => {})
}

const fails = new Map() // "ip|username" -> [waktu gagal]
function recentFails (key) {
  const list = (fails.get(key) || []).filter((t) => Date.now() - t < FAIL_WINDOW_MS)
  if (list.length) fails.set(key, list)
  else fails.delete(key)
  return list
}

function reject (done, code) {
  const err = new Error('Ditolak')
  err.returnCode = code
  done(err, false)
}

function authenticate (client, username, password, done) {
  const user = String(username ?? '').slice(0, 64)
  const pass = password ? password.toString() : ''
  const key = `${ipOf(client)}|${user}`
  if (recentFails(key).length >= MAX_FAILS) {
    security('AUTH_BLOCKED', client, `Lebih dari ${MAX_FAILS} kali gagal dalam 1 menit`, null, user)
    return reject(done, 5)
  }
  const isLocal = !client.conn.encrypted && ipOf(client) === '127.0.0.1'
  let ok = false
  if (user === BACKEND_USER) {
    ok = (isLocal || (!client.conn.encrypted && backendNet.check(ipOf(client)))) && same(pass, BACKEND_PASS)
  } else if (keys.has(user)) {
    ok = same(sha256(pass), keys.get(user)) && (isLocal || client.conn.initPsk === user)
  }
  if (!ok) {
    fails.set(key, [...recentFails(key), Date.now()])
    security('AUTH_FAILED', client, user ? 'Username atau API key salah' : 'Koneksi anonim', null, user || null)
    return reject(done, 4)
  }
  // Client ID yang sama akan mengusir koneksi lama, jadi ID milik pihak lain tidak boleh dipakai
  if (user !== BACKEND_USER && client.id !== user && (keys.has(client.id) || client.id.startsWith('init-'))) {
    security('CLIENT_ID_HIJACK', client, 'Memakai client ID milik pihak lain', null, user)
    return reject(done, 2)
  }
  fails.delete(key)
  client.initUser = user
  client.initHash = keys.get(user) ?? null
  done(null, true)
}

const isBackend = (c) => c.initUser === BACKEND_USER

function authorizePublish (client, packet, done) {
  if (!client) return done(null)
  if (packet.payload.length > MAX_PAYLOAD) {
    security('PAYLOAD_TOO_LARGE', client, `${packet.payload.length} byte`, packet.topic)
    return done(new Error('Payload terlalu besar'))
  }
  const own = `${PREFIX}${client.initUser}/`
  const allowed = isBackend(client)
    ? packet.topic.startsWith(PREFIX)
    : [`${own}telemetry`, `${own}batch`, `${own}online`].includes(packet.topic)
  if (!allowed) {
    security('ACL_PUBLISH_DENIED', client, 'Menulis ke topik yang bukan haknya', packet.topic)
    return done(new Error('Topik tidak diizinkan'))
  }
  done(null)
}

function authorizeSubscribe (client, sub, done) {
  const own = `${PREFIX}${client.initUser}/`
  if (isBackend(client) || [`${own}status`, `${own}command`].includes(sub.topic)) return done(null, sub)
  security('ACL_SUBSCRIBE_DENIED', client, 'Membaca topik yang bukan haknya', sub.topic)
  done(null, null)
}

async function main () {
  broker = await Aedes.createBroker({
    id: 'init-broker',
    authenticate,
    authorizePublish,
    authorizeSubscribe,
    heartbeatInterval: 30_000,
    connectTimeout: 10_000,
    maxSubscriptions: 20
  })
  broker.on('clientReady', (c) => log('[+]', c.initUser, ipOf(c), c.conn.encrypted ? 'TLS ' + c.conn.getCipher().name : 'lokal'))
  broker.on('clientDisconnect', (c) => log('[-]', c.initUser))
  broker.on('clientError', (c, e) => log('[!]', c.initUser ?? ipOf(c), e.message))
  broker.on('connectionError', (c, e) => log('[!]', ipOf(c), e.message))

  await refreshKeys()
  setInterval(refreshKeys, 5000)

  const localPort = Number(env.MQTT_PORT || 1883)
  for (const host of LOCAL_BIND) {
    net.createServer(broker.handle).listen(localPort, host, () => log(`MQTT lokal     ${host}:${localPort}`))
  }

  const tlsPort = Number(env.MQTT_TLS_PORT || 8883)
  const secure = tls.createServer({
    minVersion: 'TLSv1.2',
    maxVersion: 'TLSv1.2',
    ciphers: 'ECDHE-PSK-AES128-CBC-SHA256:PSK-AES128-GCM-SHA256:PSK-AES256-GCM-SHA384',
    pskCallback (socket, identity) {
      socket.initIp = socket.remoteAddress // alamat hilang setelah koneksi ditolak
      const hash = keys.get(identity)
      if (!hash) return null
      socket.initPsk = identity
      return Buffer.from(hash, 'hex')
    }
  }, broker.handle)
  secure.on('tlsClientError', (e, socket) => {
    security('TLS_FAILED', { conn: socket, id: null }, 'Koneksi tanpa kunci PSK yang benar: ' + (e.code || e.message))
  })
  secure.listen(tlsPort, '0.0.0.0', () => log(`MQTT TLS-PSK   0.0.0.0:${tlsPort}`))
}

main().catch((e) => {
  console.error(e)
  process.exit(1)
})
