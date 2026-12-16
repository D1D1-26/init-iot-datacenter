'use strict'
// Memeriksa jalur TLS-PSK 8883 memakai kunci ESP32. Jalankan: node cek-tls.js
const tls = require('node:tls')
const crypto = require('node:crypto')
const cred = require('../firmware/credentials.json')
const psk = crypto.createHash('sha256').update(cred.api_key).digest()

function attempt (name, identity, key) {
  return new Promise((resolve) => {
    const s = tls.connect({
      host: '127.0.0.1',
      port: 8883,
      ciphers: 'PSK',
      minVersion: 'TLSv1.2',
      maxVersion: 'TLSv1.2',
      checkServerIdentity: () => undefined,
      pskCallback: () => ({ identity, psk: key })
    })
    const end = (text) => { console.log(`${name}: ${text}`); s.destroy(); resolve() }
    s.on('secureConnect', () => end('diterima, ' + s.getCipher().name))
    s.on('error', (e) => end('ditolak, ' + (e.code || e.message)))
  })
}
;(async () => {
  await attempt('Kunci benar', cred.node_id, psk)
  await attempt('Kunci salah', cred.node_id, crypto.randomBytes(32))
  await attempt('Node tidak dikenal', 'INIT-NODE-99', psk)
})()
