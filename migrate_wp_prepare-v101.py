#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Skrypt przygotowujący migrację WordPress na serwer Mikr.us
- Kopiuje pliki ze źródłowego serwera
- Tworzy konfigurację Docker
- Wyświetla instrukcje dalszych kroków do wykonania ręcznie
"""

import os
import sys
import subprocess
import random
import string
import tempfile
import shutil
import stat
import getpass
from datetime import datetime


class TeeLogger:
    """Przekierowuje stdout jednocześnie na konsolę i do pliku logu"""
    def __init__(self, log_path):
        self.terminal = sys.stdout
        self.log_file = open(log_path, 'w', encoding='utf-8')
        self.log_path = log_path

    def write(self, message):
        self.terminal.write(message)
        # Usuń emoji/znaki specjalne przy zapisie do pliku (opcjonalnie)
        self.log_file.write(message)
        self.log_file.flush()

    def flush(self):
        self.terminal.flush()
        self.log_file.flush()

    def close(self):
        self.log_file.close()
        sys.stdout = self.terminal

class WordPressMigrator:
    def __init__(self):
        self.source_config = {}
        self.db_config = {}
        self.target_config = {}
        self.domain_change_info = {}
        self.temp_dir = None

    def get_source_server_details(self):
        """Pobierz dane serwera źródłowego od użytkownika"""
        print("\n🌐 Podaj dane serwera źródłowego:")

        self.source_config['host'] = input("Adres serwera źródłowego: ").strip()
        self.source_config['user'] = input("Nazwa użytkownika SSH: ").strip()
        self.source_config['password'] = getpass.getpass("Hasło SSH: ")

        wp_path = input("Ścieżka do plików WordPress (domyślnie: public_html): ").strip()
        self.source_config['wp_path'] = wp_path if wp_path else 'public_html'

        print()

    def get_source_db_details(self):
        """Pobierz dane bazy danych źródłowej"""
        print("🗄️ Podaj dane bazy danych źródłowej:")

        db_host = input("Host bazy danych (domyślnie: localhost): ").strip()
        self.db_config['host'] = db_host if db_host else 'localhost'

        db_port_input = input("Port bazy danych (domyślnie: 3306): ").strip()
        self.db_config['port'] = int(db_port_input) if db_port_input else 3306

        self.db_config['user'] = input("Użytkownik bazy danych: ").strip()
        self.db_config['password'] = getpass.getpass("Hasło do bazy danych: ")
        self.db_config['name'] = input("Nazwa bazy danych: ").strip()

        print()

    def get_target_domain_details(self):
        """Pobierz dane domeny docelowej"""
        print("🌍 Podaj dane domeny docelowej:")

        self.target_config['domain'] = input("Domena docelowa (np. blog.moja-domena.com): ").strip()

        port_input = input("Port Docker (np. 5010, domyślnie: auto): ").strip()
        if port_input:
            self.target_config['port'] = int(port_input)
        else:
            self.target_config['port'] = self.find_available_port()

        # Ścieżka docelowa
        self.target_config['path'] = f"/var/www/html/{self.target_config['domain']}"

        print()

    def find_available_port(self):
        """Znajdź dostępny port zaczynając od 5000"""
        return 5010  # Domyślny port

    def get_domain_change_info(self):
        """Pobierz informacje o zamianie domen"""
        print("🔄 Zamiana domen w bazie danych:")

        replace_choice = input("Czy chcesz zamienić domeny w bazie danych WordPress? (y/N): ").strip().lower()

        if replace_choice in ['y', 'yes']:
            self.domain_change_info['should_replace'] = True
            self.domain_change_info['old_domain'] = input("Podaj starą domenę (obecna w bazie): ").strip()
            self.domain_change_info['new_domain'] = self.target_config['domain']
            print(f"Nowa domena będzie: {self.domain_change_info['new_domain']}")
        else:
            self.domain_change_info['should_replace'] = False

        print()

    def validate_inputs(self):
        """Sprawdź poprawność danych"""
        required_fields = [
            self.source_config.get('host'),
            self.source_config.get('user'),
            self.source_config.get('wp_path'),
            self.db_config.get('name'),
            self.target_config.get('domain')
        ]
        
        if not all(required_fields):
            print("❌ Błąd: Brak wymaganych danych konfiguracji")
            return False
        return True

    def copy_wordpress_files(self):
        """Kopiuj pliki WordPress ze źródłowego serwera"""
        print("📁 Kopiowanie plików WordPress ze źródłowego serwera...")

        # Utwórz tymczasowy katalog
        self.temp_dir = tempfile.mkdtemp()
        print(f"Katalog tymczasowy: {self.temp_dir}")

        try:
            source_path = f"{self.source_config['user']}@{self.source_config['host']}:{self.source_config['wp_path']}"
            dest_path = os.path.join(self.temp_dir, "wp")

            # rsync z flagami unikającymi problemów z uprawnieniami
            cmd = [
                "rsync",
                "-rlptz",  # recursive, links, permissions, times, compress
                "-e", "ssh",
                "--exclude", "wp-content/cache/*",
                "--no-group", "--no-owner",  # Unikaj błędów chown
                source_path + "/",
                dest_path
            ]

            print(f"Uruchamiam: {' '.join(cmd)}")
            result = subprocess.run(cmd, capture_output=True, text=True)

            if result.returncode != 0:
                print(f"❌ Błąd kopiowania plików: {result.stderr}")
                return False

            print("✅ Pliki WordPress skopiowane pomyślnie")
            return True

        except Exception as e:
            print(f"❌ Błąd kopiowania plików WordPress: {str(e)}")
            shutil.rmtree(self.temp_dir, ignore_errors=True)
            self.temp_dir = None
            return False

    def clean_problematic_files(self):
        """Wyczyść problematyczne pliki konfiguracyjne"""
        print("🧹 Czyszczenie problematycznych plików...")
        
        if not self.temp_dir:
            print("⚠️ Brak katalogu tymczasowego, pomijam czyszczenie")
            return True
        
        wp_dir = os.path.join(self.temp_dir, "wp")
        
        # Usuń .user.ini (może zawierać auto_prepend_file)
        user_ini_path = os.path.join(wp_dir, ".user.ini")
        if os.path.exists(user_ini_path):
            try:
                os.remove(user_ini_path)
                print(f"  🗑️ Usunięto: .user.ini")
            except Exception as e:
                print(f"  ⚠️ Nie udało się usunąć .user.ini: {str(e)}")
        
        # Wyczyść .htaccess z dyrektyw auto_prepend_file
        htaccess_path = os.path.join(wp_dir, ".htaccess")
        if os.path.exists(htaccess_path):
            try:
                with open(htaccess_path, 'r', encoding='utf-8', errors='ignore') as f:
                    content = f.read()
                
                # Usuń linie z auto_prepend_file
                lines = content.split('\n')
                cleaned_lines = []
                removed_count = 0
                for line in lines:
                    if 'auto_prepend_file' not in line.lower():
                        cleaned_lines.append(line)
                    else:
                        removed_count += 1
                
                if removed_count > 0:
                    with open(htaccess_path, 'w', encoding='utf-8') as f:
                        f.write('\n'.join(cleaned_lines))
                    print(f"  ✅ Usunięto {removed_count} dyrektyw auto_prepend_file z .htaccess")
                else:
                    print(f"  ℹ️  .htaccess nie zawiera dyrektyw auto_prepend_file")
            except Exception as e:
                print(f"  ⚠️ Błąd czyszczenia .htaccess: {str(e)}")
        
        # Sprawdź czy istnieje wordfence-waf.php (częsty problem)
        waf_path = os.path.join(wp_dir, "wordfence-waf.php")
        if os.path.exists(waf_path):
            try:
                os.remove(waf_path)
                print(f"  🗑️ Usunięto: wordfence-waf.php (częsta przyczyna błędów)")
            except Exception as e:
                print(f"  ⚠️ Nie udało się usunąć wordfence-waf.php: {str(e)}")
        
        print("✅ Czyszczenie zakończone")
        return True

    def dump_database(self):
        """Eksportuj bazę danych"""
        print("💾 Eksportowanie bazy danych...")

        if not self.temp_dir:
            print("❌ Brak katalogu tymczasowego")
            return False

        dump_file = os.path.join(self.temp_dir, "database.sql")

        try:
            cmd = [
                "mysqldump",
                f"--host={self.db_config['host']}",
                f"--port={self.db_config['port']}",
                f"--user={self.db_config['user']}",
                f"--password={self.db_config['password']}",
                self.db_config['name']
            ]

            print(f"Uruchamiam eksport bazy danych...")
            with open(dump_file, 'w', encoding='utf-8') as f:
                result = subprocess.run(cmd, stdout=f, stderr=subprocess.PIPE, text=True)

            if result.returncode != 0:
                print(f"❌ Błąd eksportu bazy danych: {result.stderr}")
                return False

            # Sprawdź rozmiar pliku
            file_size = os.path.getsize(dump_file)
            print(f"✅ Baza danych wyeksportowana ({file_size / 1024 / 1024:.2f} MB)")
            return True

        except Exception as e:
            print(f"❌ Błąd eksportu bazy danych: {str(e)}")
            return False

    def generate_password(self, length=16):
        """Generuj bezpieczne hasło"""
        chars = string.ascii_letters + string.digits + '!@#$%^&*()_+-='
        return ''.join(random.choice(chars) for _ in range(length))

    def _update_wp_config(self, wp_dir, db_password):
        """Zaktualizuj wp-config.php do nowych danych Dockerowych"""
        wp_config_path = os.path.join(wp_dir, "wp-config.php")

        if not os.path.exists(wp_config_path):
            print("⚠️  Nie znaleziono wp-config.php — pomiń aktualizację")
            return

        print("🔧 Aktualizacja wp-config.php do konfiguracji Docker...")

        try:
            with open(wp_config_path, 'r', encoding='utf-8', errors='ignore') as f:
                content = f.read()

            import re

            # Mapowanie: stare wartości → nowe wartości Dockerowe
            replacements = {
                'DB_NAME': 'wpdb',
                'DB_USER': 'wpuser',
                'DB_PASSWORD': db_password,
                'DB_HOST': 'db',
            }

            for constant, new_value in replacements.items():
                # Dopasuj: define('DB_NAME', 'cokolwiek');
                pattern = r"(define\s*\(\s*['\"]" + constant + r"['\"]\s*,\s*['\"])([^'\"]*?)(['\"])"
                match = re.search(pattern, content)
                if match:
                    old_value = match.group(2)
                    content = re.sub(pattern, r"\g<1>" + re.escape(new_value).replace('\\', '\\\\') + r"\3", content)
                    print(f"  ✅ {constant}: '{old_value}' → '{new_value}'")
                else:
                    print(f"  ⚠️  Nie znaleziono {constant} w wp-config.php")

            # Usuń WP_CACHE (unikaj problemów z cache ze starego serwera)
            content = re.sub(r"define\s*\(\s*['\"]WP_CACHE['\"]\s*,\s*\w+\s*\)\s*;\s*\n?", "", content)
            print("  🗑️ Usunięto WP_CACHE")

            with open(wp_config_path, 'w', encoding='utf-8') as f:
                f.write(content)

            print("✅ wp-config.php zaktualizowany pomyślnie")

        except Exception as e:
            print(f"❌ Błąd aktualizacji wp-config.php: {str(e)}")


    def create_docker_setup(self):
        """Utwórz konfigurację Docker"""
        print(f"🐳 Tworzenie konfiguracji Docker dla {self.target_config['domain']}...")

        domain = self.target_config['domain']
        name = domain.replace('.', '-')
        port = self.target_config['port']
        target_path = self.target_config['path']

        # Utwórz katalog docelowy
        os.makedirs(target_path, exist_ok=True)
        print(f"📁 Utworzono katalog: {target_path}")

        # Generuj hasła
        db_password = self.generate_password()
        root_password = self.generate_password()

        # docker-compose.yml
        docker_compose_content = f'''services:
  wordpress:
    image: wordpress:php8.2-fpm
    container_name: {name}-wp
    restart: always
    environment:
      WORDPRESS_DB_HOST: db
      WORDPRESS_DB_USER: wpuser
      WORDPRESS_DB_PASSWORD: '{db_password}'
      WORDPRESS_DB_NAME: wpdb
    volumes:
      - ./wp:/var/www/html
      - ./uploads.ini:/usr/local/etc/php/conf.d/uploads.ini
    networks:
      - lokalna
    logging:
      driver: json-file
      options:
        max-size: "50m"
        max-file: "3"

  db:
    image: mysql:5.7
    container_name: {name}-db
    restart: always
    environment:
      MYSQL_DATABASE: wpdb
      MYSQL_USER: wpuser
      MYSQL_PASSWORD: '{db_password}'
      MYSQL_ROOT_PASSWORD: '{root_password}'
    volumes:
      - ./db:/var/lib/mysql
    networks:
      - lokalna
    logging:
      driver: json-file
      options:
        max-size: "50m"
        max-file: "3"

  nginx:
    image: nginx:latest
    container_name: {name}-nginx
    restart: always
    ports:
      - "{port}:80"
    volumes:
      - ./nginx/default.conf:/etc/nginx/conf.d/default.conf
      - ./wp:/var/www/html:ro
    depends_on:
      - wordpress
    networks:
      - lokalna
    logging:
      driver: json-file
      options:
        max-size: "50m"
        max-file: "3"

networks:
  lokalna:
'''

        docker_compose_path = os.path.join(target_path, "docker-compose.yml")
        with open(docker_compose_path, 'w', encoding='utf-8') as f:
            f.write(docker_compose_content)
        print(f"📄 Utworzono: docker-compose.yml")

        # uploads.ini
        uploads_ini_content = '''file_uploads = On
upload_max_filesize = 2560M
post_max_size = 2560M
memory_limit = 3000M
max_execution_time = 900
max_input_time = 900
'''

        uploads_ini_path = os.path.join(target_path, "uploads.ini")
        with open(uploads_ini_path, 'w', encoding='utf-8') as f:
            f.write(uploads_ini_content)
        print(f"📄 Utworzono: uploads.ini")

        # nginx/default.conf (dla kontenera)
        nginx_dir = os.path.join(target_path, "nginx")
        os.makedirs(nginx_dir, exist_ok=True)

        nginx_default_conf_content = f'''server {{
    listen 80;
    listen [::]:80;
    server_name {domain} www.{domain};

    root /var/www/html;
    index index.php index.html;

    location / {{
        try_files $uri $uri/ /index.php?$args;
    }}

    location ~ \\.php$ {{
        include fastcgi_params;
        fastcgi_pass wordpress:9000;
        fastcgi_index index.php;
        fastcgi_param SCRIPT_FILENAME /var/www/html$fastcgi_script_name;
        fastcgi_param HTTPS on;
    }}

    location ~ /\\.ht {{ deny all; }}
    location ~* \\.(env|sql|bak|ini|log|conf|yml|yaml|txt|zip|tar|gz|rar)$ {{ deny all; }}
    location = /docker-compose.yml {{ deny all; }}
    location = /passwords.txt       {{ deny all; }}
    location = /.env                {{ deny all; }}
    location = /xmlrpc.php          {{ deny all; }}
    location /wp-admin/ {{ allow 127.0.0.1; deny all; }}
}}
'''

        nginx_default_conf_path = os.path.join(nginx_dir, "default.conf")
        with open(nginx_default_conf_path, 'w', encoding='utf-8') as f:
            f.write(nginx_default_conf_content)
        print(f"📄 Utworzono: nginx/default.conf")

        # passwords.txt
        passwords_path = os.path.join(target_path, "passwords.txt")
        with open(passwords_path, 'w', encoding='utf-8') as f:
            f.write(f"DB_PASSWORD: {db_password}\n")
            f.write(f"ROOT_PASSWORD: {root_password}\n")
        print(f"🔒 Zapisano hasła: passwords.txt")

        # Przenieś pliki WordPress do katalogu docelowego
        if self.temp_dir:
            wp_source_dir = os.path.join(self.temp_dir, "wp")
            wp_target_dir = os.path.join(target_path, "wp")
            if os.path.exists(wp_source_dir):
                shutil.copytree(wp_source_dir, wp_target_dir, dirs_exist_ok=True, ignore_dangling_symlinks=True)
                print(f"📁 Przeniesiono pliki WordPress do: {wp_target_dir}")

                # Zaktualizuj wp-config.php do nowych danych Dockerowych
                self._update_wp_config(wp_target_dir, db_password)

                # Zmień właściciela na www-data (wymagane przez kontener PHP-FPM)
                try:
                    subprocess.run(["chown", "-R", "www-data:www-data", wp_target_dir], check=True)
                    print(f"🔑 Zmieniono właściciela plików WordPress na www-data:www-data")
                except subprocess.CalledProcessError as e:
                    print(f"⚠️  Nie udało się zmienić właściciela (chown): {e}")

        # Przenieś bazę danych
        db_source = os.path.join(self.temp_dir, "database.sql")
        db_target = os.path.join(target_path, "database.sql")
        if os.path.exists(db_source):
            shutil.copy2(db_source, db_target)
            print(f"📁 Przeniesiono bazę danych: database.sql")

        # Zapisz hasła do późniejszego użycia
        self.db_password = db_password
        self.root_password = root_password

        print("✅ Konfiguracja Docker utworzona pomyślnie")
        return True

    def print_manual_instructions(self):
        """Wyświetl instrukcje ręcznego dokończenia migracji"""
        domain = self.target_config['domain']
        name = domain.replace('.', '-')
        port = self.target_config['port']
        target_path = self.target_config['path']

        print("\n" + "=" * 70)
        print("📋 INSTRUKCJA DOKOŃCZENIA MIGRACJI")
        print("=" * 70)

        print("\n🔹 KROK 1: Uruchom kontenery Docker")
        print("-" * 50)
        print(f"cd {target_path}")
        print("docker compose up -d")
        print("\n⏳ Poczekaj ~30 sekund aż MySQL wstanie...")

        print("\n🔹 KROK 2: Zaimportuj bazę danych")
        print("-" * 50)
        print("# Skopiuj plik SQL do kontenera MySQL:")
        print(f"docker cp database.sql {name}-db:/tmp/import.sql")
        print("\n# Zaimportuj bazę danych:")
        print(f"docker exec {name}-db mysql -u root -p'{self.root_password}' wpdb -e 'source /tmp/import.sql'")

        if self.domain_change_info.get('should_replace', False):
            print("\n🔹 KROK 2A: Zamiana domen w bazie (opcjonalne)")
            print("-" * 50)
            old_domain = self.domain_change_info['old_domain']
            new_domain = self.domain_change_info['new_domain']
            print(f"docker exec {name}-db mysql -u root -p'{self.root_password}' wpdb -e \"UPDATE wp_options SET option_value = replace(option_value, 'http://{old_domain}', 'http://{new_domain}');\"")
            print(f"docker exec {name}-db mysql -u root -p'{self.root_password}' wpdb -e \"UPDATE wp_options SET option_value = replace(option_value, 'https://{old_domain}', 'https://{new_domain}');\"")
            print(f"docker exec {name}-db mysql -u root -p'{self.root_password}' wpdb -e \"UPDATE wp_posts SET guid = replace(guid, 'http://{old_domain}', 'http://{new_domain}');\"")
            print(f"docker exec {name}-db mysql -u root -p'{self.root_password}' wpdb -e \"UPDATE wp_posts SET post_content = replace(post_content, 'http://{old_domain}', 'http://{new_domain}');\"")
            print(f"docker exec {name}-db mysql -u root -p'{self.root_password}' wpdb -e \"UPDATE wp_postmeta SET meta_value = replace(meta_value, 'http://{old_domain}', 'http://{new_domain}');\"")

        print("\n🔹 KROK 3: Przygotuj konfigurację Nginx (reverse proxy)")
        print("-" * 50)
        print("⚠️  Ten krok musisz wykonać RĘCZNIE!")
        print(f"\nUtwórz plik konfiguracyjny Nginx dla domeny {domain}:")
        print(f"   📄 /etc/nginx/sites-available/{domain}.conf")
        print(f"\nNastępnie utwórz symlink aktywujący konfigurację:")
        print(f"   🔗 /etc/nginx/sites-enabled/{domain}.conf -> /etc/nginx/sites-available/{domain}.conf")
        print(f"\n   ln -s /etc/nginx/sites-available/{domain}.conf /etc/nginx/sites-enabled/{domain}.conf")
        print(f"\nKonfiguracja powinna zawierać reverse proxy kierujący ruch na port {port},")
        print(f"obsługę HTTPS (certyfikat SSL), przekierowanie HTTP→HTTPS oraz www→{domain}.")
        print(f"Pamiętaj o nagłówkach bezpieczeństwa (X-Frame-Options, HSTS, itp.).")

        print("\n🔹 KROK 4: Uzyskaj certyfikat SSL (Let's Encrypt)")
        print("-" * 50)
        print(f"certbot --nginx -d {domain} -d www.{domain} --non-interactive --agree-tos --email twoj@email.com")
        print("\n⚠️  Podmień 'twoj@email.com' na swój prawdziwy adres e-mail!")

        print("\n🔹 KROK 5: Przeładuj nginx")
        print("-" * 50)
        print("# Sprawdź poprawność konfiguracji:")
        print("nginx -t")
        print("\n# Przeładuj nginx:")
        print("systemctl reload nginx")

        print("\n🔹 KROK 6: Sprawdź czy wszystko działa")
        print("-" * 50)
        print(f"# Sprawdź czy kontenery działają:")
        print(f"docker ps | grep {name}")
        print(f"\n# Odwiedź stronę: https://{domain}")

        print("\n" + "=" * 70)
        print("📁 Lokalizacja plików:")
        print(f"   {target_path}")
        print(f"\n🔑 Hasła zapisane w:")
        print(f"   {target_path}/passwords.txt")
        print(f"\n⚙️  Konfiguracja nginx (do utworzenia ręcznie):")
        print(f"   /etc/nginx/sites-available/{domain}.conf")
        print(f"   /etc/nginx/sites-enabled/{domain}.conf")
        print("=" * 70)

    def run_migration(self):
        """Uruchom proces przygotowania migracji"""
        print("🚀 Rozpoczynam przygotowanie migracji WordPress...\n")

        if not self.validate_inputs():
            return False

        # KROK 1: Kopiuj pliki
        if not self.copy_wordpress_files():
            print("❌ Nie udało się skopiować plików WordPress")
            return False

        # KROK 2: Wyczyść problematyczne pliki
        if not self.clean_problematic_files():
            print("⚠️  Nie udało się wyczyścić plików (kontynuuję...)")

        # KROK 3: Eksportuj bazę danych
        if not self.dump_database():
            print("❌ Nie udało się wyeksportować bazy danych")
            return False

        # KROK 4: Utwórz konfigurację Docker
        if not self.create_docker_setup():
            print("❌ Nie udało się utworzyć konfiguracji Docker")
            return False

        # KROK 5: Wyświetl instrukcje
        self.print_manual_instructions()

        return True


def main():
    # Inicjalizacja logowania
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_filename = f"migration_{timestamp}.log"
    log_path = os.path.join(os.getcwd(), log_filename)
    logger = TeeLogger(log_path)
    sys.stdout = logger

    print("🚀 Narzędzie przygotowujące migrację WordPress na Mikr.us")
    print("Skrypt przygotuje wszystkie pliki, ale wymaga ręcznego dokończenia")
    print(f"📝 Log zapisywany do: {log_path}\n")

    migrator = WordPressMigrator()

    # Pobierz dane od użytkownika
    migrator.get_source_server_details()
    migrator.get_source_db_details()
    migrator.get_target_domain_details()
    migrator.get_domain_change_info()

    # Podsumowanie
    print("✅ Podsumowanie migracji:")
    print(f"   Serwer źródłowy: {migrator.source_config['user']}@{migrator.source_config['host']}")
    print(f"   Ścieżka WordPress: {migrator.source_config['wp_path']}")
    print(f"   Baza danych: {migrator.db_config['user']}@{migrator.db_config['host']}:{migrator.db_config['port']}/{migrator.db_config['name']}")
    print(f"   Domena docelowa: {migrator.target_config['domain']} na porcie {migrator.target_config['port']}")

    if migrator.domain_change_info.get('should_replace', False):
        print(f"   Zamiana domen: {migrator.domain_change_info['old_domain']} → {migrator.domain_change_info['new_domain']}")
    else:
        print("   Zamiana domen: NIE")

    print()

    response = input("Czy kontynuować przygotowanie migracji? (y/N): ").strip().lower()
    if response not in ['y', 'yes']:
        print("Anulowano.")
        return

    # Uruchom migrację
    success = migrator.run_migration()

    if success:
        print("\n✨ Przygotowanie migracji zakończone pomyślnie!")
        print("📋 Wykonaj kroki z instrukcji powyżej, aby dokończyć migrację.")
    else:
        print("\n❌ Przygotowanie migracji nie powiodło się.")

    # Zamknij logger
    print(f"\n📝 Pełny log migracji zapisany w: {log_path}")
    logger.close()


if __name__ == "__main__":
    main()
