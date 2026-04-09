# WordPress Migration Tool for Mikr.us

A Python console application that migrates WordPress installations from any hosting provider to a Mikr.us server using Docker containers.

## Features

- Securely copies WordPress files via SCP/SSH from source server
- Dumps database with automatic fallback to local dump method if remote connection fails
- Creates Docker containers (WordPress, MySQL, Nginx) for the new installation
- Automatically sets up SSL certificates using Let's Encrypt
- Configures nginx reverse proxy for the new domain
- Option to replace domain names in the database during migration
- Generates strong passwords for database access

## Prerequisites

- Python 3.6+
- SSH access to source server with appropriate credentials
- MySQL access to source database
- Root access to target Mikr.us server
- Docker and Docker Compose installed on target server
- Certbot installed for SSL certificate management
- rsync and mysqldump available on source server

## Installation

1. Clone or download this repository
2. Make sure you have Python 3.6+ installed
3. Install required Python packages (if any additional ones are needed):

```bash
pip install -r requirements.txt
```

## Usage

Run the migration tool:

```bash
python migrate_wp.py
```

Follow the interactive prompts to enter:

### Source Server Information
- Source server host/IP address
- SSH username and password
- Path to WordPress files (default: public_html)

### Source Database Information
- Database host, port, username, password, and name
- The tool will attempt remote connection first, and fall back to local dump method if needed

### Target Domain Information
- New domain name for the migrated WordPress site
- Port for the Docker instance (will auto-assign if not specified)

### Domain Replacement (Optional)
- Option to replace old domain with new domain in the WordPress database
- Required if the WordPress site uses hardcoded domain references

## How It Works

1. **File Transfer**: Copies WordPress files from source server using rsync over SSH
2. **Database Migration**: Attempts to connect to the database remotely, falls back to creating a dump script on the source server if needed
3. **Docker Setup**: Creates a complete Docker environment with WordPress, MySQL, and Nginx containers
4. **Database Import**: Imports the database dump into the Docker MySQL container
5. **Domain Replacement**: Optionally updates domain references in the database
6. **SSL Configuration**: Sets up Let's Encrypt SSL certificates for the new domain
7. **Nginx Proxy**: Configures nginx reverse proxy to serve the site on ports 80/443

## Security Notes

- Passwords are temporarily stored in memory during the migration process
- Database passwords are saved to a file in the site directory after creation
- All communications with the source server happen over SSH
- SSL certificates are automatically provisioned via Let's Encrypt

## Troubleshooting

- If SSH key authentication is preferred over password, ensure your keys are properly set up
- Make sure the target port is available and not in use by another service
- Verify that the source database allows remote connections or that mysqldump is available on the source server
- Check that the target server has sufficient disk space for the WordPress files and database

## Support

This tool is designed specifically for migrating WordPress installations to Mikr.us servers with the Docker setup described in the documentation. Modifications may be needed for other hosting environments.

## License

MIT License - see [LICENSE.md](LICENSE.md) for details.

## Author

**Tomasz Lebioda** — [tomlebioda.com](https://tomlebioda.com) — [hello@tomlebioda.com](mailto:hello@tomlebioda.com)
