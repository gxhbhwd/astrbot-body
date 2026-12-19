FROM php:8.2-apache
COPY index.php reward.png /var/www/html/
COPY sync.php /var/www/html/
RUN mkdir -p /var/www/html/files && chown -R www-data:www-data /var/www/html
