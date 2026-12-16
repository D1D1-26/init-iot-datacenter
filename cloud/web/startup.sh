#!/bin/bash
# Dijalankan App Service tiap kontainer menyala. Aplikasi dibuka ke disk lokal karena /home adalah disk jaringan yang lambat.
set -e
rm -rf /var/www/init && mkdir -p /var/www/init
tar --no-same-owner -xzf /home/site/wwwroot/web.tgz -C /var/www/init
cd /var/www/init
mkdir -p storage/framework/{cache/data,sessions,views} storage/logs bootstrap/cache
php artisan config:cache
php artisan route:cache
php artisan view:cache
chown -R www-data:www-data storage bootstrap/cache

# Akun database dibatasi 10 koneksi, jadi jumlah proses PHP juga dibatasi
printf '[www]\npm = dynamic\npm.max_children = 6\npm.start_servers = 2\npm.min_spare_servers = 1\npm.max_spare_servers = 3\n' > /usr/local/etc/php-fpm.d/zzz-init.conf

cp /home/site/wwwroot/nginx.conf /etc/nginx/sites-available/default
service nginx reload || service nginx restart
php artisan init:check || true   # hasilnya terlihat di log App Service
