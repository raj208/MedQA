# 🚀 AWS EC2 Deployment Guide — MedQA Application

> Complete step-by-step procedure to deploy your FastAPI-based Medical Evidence Synthesis app to an AWS EC2 instance.

---

## Table of Contents

1. [Prerequisites](#1-prerequisites)
2. [Launch an EC2 Instance](#2-launch-an-ec2-instance)
3. [Connect to Your Instance via SSH](#3-connect-to-your-instance-via-ssh)
4. [Server Initial Setup](#4-server-initial-setup)
5. [Transfer Your Project to EC2](#5-transfer-your-project-to-ec2)
6. [Python Environment & Dependencies](#6-python-environment--dependencies)
7. [Configure Environment Variables](#7-configure-environment-variables)
8. [Test the Application Manually](#8-test-the-application-manually)
9. [Set Up Systemd Service (Auto-Start)](#9-set-up-systemd-service-auto-start)
10. [Set Up Nginx Reverse Proxy](#10-set-up-nginx-reverse-proxy)
11. [Configure Firewall (Security Group)](#11-configure-firewall-security-group)
12. [Optional — Custom Domain & SSL](#12-optional--custom-domain--ssl)
13. [Alternative — Docker-Based Deployment](#13-alternative--docker-based-deployment)
14. [Production Hardening Checklist](#14-production-hardening-checklist)
15. [Common Troubleshooting](#15-common-troubleshooting)

---

## 1. Prerequisites

Before you begin, make sure you have:

| Requirement | Details |
|---|---|
| **AWS Account** | Free-tier eligible works for testing |
| **Local Git repo** | Your `new-med-assist` project pushed to GitHub/GitLab (recommended), or ready to SCP |
| **SSH Client** | Built-in on macOS/Linux; use PuTTY or Windows Terminal on Windows |
| **OpenAI API Key** | Your key for `gpt-4o-mini` calls |

> [!IMPORTANT]
> Your project uses `torch`, `transformers`, `sentence-transformers`, and NLI models. These are memory-intensive. You'll need **at least a `t3.medium` (4 GB RAM)** instance — ideally `t3.large` (8 GB RAM) for comfortable operation.

---

## 2. Launch an EC2 Instance

### Step 2.1 — Go to EC2 Dashboard

1. Log in to [AWS Console](https://console.aws.amazon.com/)
2. Search for **EC2** in the top search bar → Click **EC2**
3. Click **"Launch Instance"**

### Step 2.2 — Configure Instance Settings

| Setting | Recommended Value |
|---|---|
| **Name** | `medqa-server` |
| **AMI (OS)** | **Ubuntu Server 24.04 LTS** (Free tier eligible) |
| **Instance Type** | `t3.large` (8 GB RAM, 2 vCPU) — minimum `t3.medium` |
| **Key Pair** | Create a new key pair → name it `medqa-key` → download the `.pem` file |
| **Storage** | 30 GB gp3 (default 8 GB is too small for PyTorch models) |

### Step 2.3 — Network & Security Group

Under **Network settings**, create a new security group with these rules:

| Type | Protocol | Port Range | Source | Purpose |
|---|---|---|---|---|
| SSH | TCP | 22 | My IP | SSH access |
| HTTP | TCP | 80 | 0.0.0.0/0 | Web traffic |
| HTTPS | TCP | 443 | 0.0.0.0/0 | Secure web traffic |
| Custom TCP | TCP | 8000 | My IP | Direct Uvicorn access (for testing) |

### Step 2.4 — Launch

Click **"Launch Instance"**. Wait ~1 minute for the instance to be in **Running** state.

> [!TIP]
> Note down your instance's **Public IPv4 address** from the EC2 dashboard — you'll need it for SSH and accessing the app.

---

## 3. Connect to Your Instance via SSH

### On Windows (PowerShell or Windows Terminal)

```powershell
# Move your key to a safe location and set permissions
Move-Item .\medqa-key.pem ~\.ssh\medqa-key.pem

# Connect to your instance (replace <YOUR_PUBLIC_IP>)
ssh -i ~/.ssh/medqa-key.pem ubuntu@<YOUR_PUBLIC_IP>
```

> [!NOTE]
> If you get a "permissions are too open" error on Windows, right-click the `.pem` file → Properties → Security → Advanced → Disable inheritance → Remove all users except your own.

### On macOS/Linux

```bash
chmod 400 ~/Downloads/medqa-key.pem
ssh -i ~/Downloads/medqa-key.pem ubuntu@<YOUR_PUBLIC_IP>
```

---

## 4. Server Initial Setup

Once connected via SSH, run these commands:

```bash
# Update system packages
sudo apt update && sudo apt upgrade -y

# Install essential tools
sudo apt install -y python3.12 python3.12-venv python3-pip git nginx curl unzip

# Verify Python version
python3 --version
# Expected: Python 3.12.x

# Create a dedicated app directory
sudo mkdir -p /opt/medqa
sudo chown ubuntu:ubuntu /opt/medqa
```

---

## 5. Transfer Your Project to EC2

### Option A — Using Git (Recommended)

```bash
# On the EC2 instance
cd /opt/medqa

# Clone your repository
git clone https://github.com/<your-username>/new-med-assist.git .
```

> [!WARNING]
> Make sure your `.env` file is in `.gitignore` (it already is). Never push API keys to Git. You'll create the `.env` file manually on the server in Step 7.

### Option B — Using SCP (Direct File Transfer)

```powershell
# From your LOCAL Windows machine (PowerShell)
scp -i ~/.ssh/medqa-key.pem -r "C:\Users\rajen\OneDrive\Desktop\new-med-assist\*" ubuntu@<YOUR_PUBLIC_IP>:/opt/medqa/
```

> [!IMPORTANT]
> Do NOT transfer the `myenv/` (local virtualenv) or `__pycache__/` directories. They won't work on Linux. Exclude them:

```powershell
# Better approach — use rsync via WSL, or create a zip excluding unnecessary files
# From your local machine:
cd "C:\Users\rajen\OneDrive\Desktop\new-med-assist"

# Create a clean zip (PowerShell)
Compress-Archive -Path app, frontend, data, requirements.txt, .gitignore, doc.py -DestinationPath medqa-deploy.zip

# Upload the zip
scp -i ~/.ssh/medqa-key.pem medqa-deploy.zip ubuntu@<YOUR_PUBLIC_IP>:/opt/medqa/

# On EC2:
cd /opt/medqa
unzip medqa-deploy.zip
```

### Transfer ChromaDB Data

If your `.chroma/` directory has pre-built vector data:

```powershell
# From local machine
scp -i ~/.ssh/medqa-key.pem -r "C:\Users\rajen\OneDrive\Desktop\new-med-assist\.chroma" ubuntu@<YOUR_PUBLIC_IP>:/opt/medqa/
```

---

## 6. Python Environment & Dependencies

```bash
# On EC2 instance
cd /opt/medqa

# Create virtual environment
python3 -m venv venv
source venv/bin/activate

# Upgrade pip
pip install --upgrade pip

# Install dependencies (this will take a few minutes)
pip install -r requirements.txt
```

> [!CAUTION]
> If the instance runs **out of memory** during PyTorch installation, create a swap file:
> ```bash
> sudo fallocate -l 4G /swapfile
> sudo chmod 600 /swapfile
> sudo mkswap /swapfile
> sudo swapon /swapfile
> # Make permanent
> echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
> ```
> Then retry `pip install -r requirements.txt`.

---

## 7. Configure Environment Variables

```bash
# Create the .env file on the server
nano /opt/medqa/.env
```

Add the following content:

```env
OPENAI_API_KEY=sk-proj-YOUR_ACTUAL_API_KEY_HERE
```

Save and exit (`Ctrl+X` → `Y` → `Enter`).

> [!CAUTION]
> **Never commit or expose your API key.** The `.env` file is already in `.gitignore`. On the server, restrict its permissions:
> ```bash
> chmod 600 /opt/medqa/.env
> ```

---

## 8. Test the Application Manually

```bash
cd /opt/medqa
source venv/bin/activate

# Run the app on all interfaces so it's accessible externally
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

You should see:

```
Warming up embedding model...
Warming up NLI model...
Ready. Collection 'medical_articles' has X chunks.
INFO:     Uvicorn running on http://0.0.0.0:8000
```

### Verify from your browser:

| URL | Expected |
|---|---|
| `http://<YOUR_PUBLIC_IP>:8000/` | JSON: `{"app":"MedQA","version":"0.1.0","status":"ok"}` |
| `http://<YOUR_PUBLIC_IP>:8000/health` | JSON: `{"status":"healthy"}` |
| `http://<YOUR_PUBLIC_IP>:8000/ui` | Your frontend UI |

Press `Ctrl+C` to stop once verified.

---

## 9. Set Up Systemd Service (Auto-Start)

This ensures your app starts automatically on boot and restarts on crashes.

```bash
sudo nano /etc/systemd/system/medqa.service
```

Paste the following:

```ini
[Unit]
Description=MedQA FastAPI Application
After=network.target

[Service]
Type=simple
User=ubuntu
Group=ubuntu
WorkingDirectory=/opt/medqa
Environment="PATH=/opt/medqa/venv/bin:/usr/bin"
EnvironmentFile=/opt/medqa/.env
ExecStart=/opt/medqa/venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 2
Restart=always
RestartSec=5
StandardOutput=journal
StandardError=journal

# Security hardening
NoNewPrivileges=true
ProtectSystem=strict
ReadWritePaths=/opt/medqa

[Install]
WantedBy=multi-user.target
```

> [!NOTE]
> We bind to `127.0.0.1` (not `0.0.0.0`) because Nginx will proxy traffic. Direct access on port 8000 is no longer needed.

Enable and start the service:

```bash
# Reload systemd to pick up the new service file
sudo systemctl daemon-reload

# Enable the service to start on boot
sudo systemctl enable medqa

# Start the service now
sudo systemctl start medqa

# Check status
sudo systemctl status medqa
```

### Useful Service Commands

```bash
# View logs (live)
sudo journalctl -u medqa -f

# Restart after code changes
sudo systemctl restart medqa

# Stop the service
sudo systemctl stop medqa
```

---

## 10. Set Up Nginx Reverse Proxy

Nginx sits in front of Uvicorn to handle TLS, static files, and connection management.

```bash
sudo nano /etc/nginx/sites-available/medqa
```

Paste the following:

```nginx
server {
    listen 80;
    server_name _;  # Replace _ with your domain name if you have one

    # Security headers
    add_header X-Frame-Options "SAMEORIGIN" always;
    add_header X-Content-Type-Options "nosniff" always;
    add_header X-XSS-Protection "1; mode=block" always;

    # Max upload size (for future PDF uploads, etc.)
    client_max_body_size 10M;

    # Proxy API requests to Uvicorn
    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;

        # WebSocket support (if needed in future)
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";

        # Timeouts — LLM calls can be slow
        proxy_read_timeout 120s;
        proxy_connect_timeout 10s;
        proxy_send_timeout 120s;
    }
}
```

Enable the site and restart Nginx:

```bash
# Create a symbolic link to enable the site
sudo ln -s /etc/nginx/sites-available/medqa /etc/nginx/sites-enabled/

# Remove the default site (optional)
sudo rm /etc/nginx/sites-enabled/default

# Test the Nginx configuration
sudo nginx -t

# Restart Nginx
sudo systemctl restart nginx
sudo systemctl enable nginx
```

### Verify

Visit `http://<YOUR_PUBLIC_IP>/` in your browser — you should see the MedQA JSON response.  
Visit `http://<YOUR_PUBLIC_IP>/ui` to see the frontend.

---

## 11. Configure Firewall (Security Group)

Now that Nginx is handling traffic on port 80/443, you can **remove** the custom TCP rule for port 8000 in your EC2 Security Group:

1. Go to EC2 Dashboard → **Security Groups**
2. Select your instance's security group
3. Edit **Inbound Rules** → Remove the port `8000` rule
4. Keep ports `22`, `80`, and `443`

---

## 12. Optional — Custom Domain & SSL

### Step 12.1 — Point Your Domain to EC2

1. Go to your domain registrar (Namecheap, GoDaddy, Route 53, etc.)
2. Create an **A record** pointing to your EC2 Public IP:
   ```
   Type: A
   Name: @ (or subdomain like "medqa")
   Value: <YOUR_PUBLIC_IP>
   TTL: 300
   ```

### Step 12.2 — Install SSL with Let's Encrypt

```bash
# Install Certbot
sudo apt install -y certbot python3-certbot-nginx

# Get and install the certificate (replace with your domain)
sudo certbot --nginx -d your-domain.com

# Auto-renewal is set up automatically. Test it:
sudo certbot renew --dry-run
```

### Step 12.3 — Update Nginx

After Certbot runs, it will automatically update your Nginx config to handle HTTPS and redirect HTTP to HTTPS.

Update the `server_name` in `/etc/nginx/sites-available/medqa`:

```nginx
server_name your-domain.com;
```

---

## 13. Alternative — Docker-Based Deployment

If you prefer using Docker, here are the files to add to your project:

### Dockerfile

```dockerfile
FROM python:3.12-slim

# Set working directory
WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc g++ && \
    rm -rf /var/lib/apt/lists/*

# Copy requirements first (Docker cache optimization)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY app/ ./app/
COPY frontend/ ./frontend/
COPY data/ ./data/

# Copy ChromaDB data if pre-built
COPY .chroma/ ./.chroma/

# Expose port
EXPOSE 8000

# Health check
HEALTHCHECK --interval=30s --timeout=10s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

# Start the application
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "2"]
```

### Docker Deployment Commands on EC2

```bash
# Install Docker on Ubuntu
sudo apt update
sudo apt install -y docker.io docker-compose-v2
sudo usermod -aG docker ubuntu
# Log out and back in for group changes to take effect

# Build and run
cd /opt/medqa
docker build -t medqa:latest .
docker run -d \
    --name medqa \
    --restart unless-stopped \
    -p 8000:8000 \
    --env-file .env \
    -v $(pwd)/.chroma:/app/.chroma \
    medqa:latest

# Check logs
docker logs -f medqa
```

---

## 14. Production Hardening Checklist

| # | Task | Command / Action |
|---|---|---|
| 1 | **Lock down CORS** | In `app/main.py`, replace `allow_origins=["*"]` with `allow_origins=["https://your-domain.com"]` |
| 2 | **Set up swap** | See Step 6 swap instructions |
| 3 | **Enable UFW firewall** | `sudo ufw allow 22,80,443/tcp && sudo ufw enable` |
| 4 | **Set up log rotation** | `sudo nano /etc/logrotate.d/medqa` — rotate weekly, keep 4 weeks |
| 5 | **Monitor with CloudWatch** | Install CloudWatch agent for CPU/memory alerts |
| 6 | **Restrict SSH** | In Security Group, restrict port 22 to **your IP only** |
| 7 | **Auto-updates** | `sudo apt install unattended-upgrades && sudo dpkg-reconfigure -plow unattended-upgrades` |
| 8 | **Backup .chroma** | Set up cron to back up ChromaDB: `0 2 * * * tar czf /opt/backups/chroma-$(date +\%F).tar.gz /opt/medqa/.chroma` |
| 9 | **Use Elastic IP** | Allocate an Elastic IP so your public IP doesn't change on reboot |
| 10 | **Rate limiting** | Add Nginx rate limiting to prevent abuse |

---

## 15. Common Troubleshooting

### App won't start — "ModuleNotFoundError"

```bash
# Make sure you're in the venv
source /opt/medqa/venv/bin/activate
# Make sure you're in the right directory
cd /opt/medqa
# Try running again
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

### Out of memory (OOM killed)

```bash
# Check if the process was killed
sudo dmesg | grep -i oom

# Solution: Add swap (see Step 6) or upgrade to a larger instance
```

### Nginx returns 502 Bad Gateway

```bash
# Check if the app is running
sudo systemctl status medqa

# Check if Uvicorn is listening
sudo ss -tlnp | grep 8000

# Check Nginx error logs
sudo tail -50 /var/log/nginx/error.log
```

### Models not downloading (HuggingFace timeout)

```bash
# The embedding model and NLI model download on first startup
# If it times out, try manually downloading:
source /opt/medqa/venv/bin/activate
python3 -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('BAAI/bge-small-en-v1.5')"
python3 -c "from transformers import pipeline; pipeline('text-classification', model='MoritzLaurer/DeBERTa-v3-base-mnli-fever-anli')"
```

### Permission denied on .env

```bash
sudo chown ubuntu:ubuntu /opt/medqa/.env
chmod 600 /opt/medqa/.env
```

### Can't connect to EC2 at all

- Verify the instance is **Running** in the EC2 dashboard
- Check your **Security Group** allows inbound traffic on port 22 from your IP
- Make sure you're using the correct key pair `.pem` file
- Verify the **public IP** hasn't changed (use Elastic IP to prevent this)

---

## 📋 Quick Reference — Full Deployment Sequence

```bash
# === ON YOUR LOCAL MACHINE ===
# 1. Push code to GitHub
git add -A && git commit -m "deploy" && git push

# 2. SSH into EC2
ssh -i ~/.ssh/medqa-key.pem ubuntu@<YOUR_PUBLIC_IP>

# === ON EC2 ===
# 3. Initial setup
sudo apt update && sudo apt upgrade -y
sudo apt install -y python3.12 python3.12-venv python3-pip git nginx

# 4. Clone project
sudo mkdir -p /opt/medqa && sudo chown ubuntu:ubuntu /opt/medqa
cd /opt/medqa
git clone https://github.com/<you>/new-med-assist.git .

# 5. Python env
python3 -m venv venv && source venv/bin/activate
pip install --upgrade pip && pip install -r requirements.txt

# 6. Environment variables
echo 'OPENAI_API_KEY=sk-proj-YOUR_KEY' > .env
chmod 600 .env

# 7. Test
uvicorn app.main:app --host 0.0.0.0 --port 8000  # Ctrl+C after verifying

# 8. Systemd service (copy the service file from Step 9)
sudo systemctl daemon-reload && sudo systemctl enable medqa && sudo systemctl start medqa

# 9. Nginx (copy the config from Step 10)
sudo ln -s /etc/nginx/sites-available/medqa /etc/nginx/sites-enabled/
sudo rm /etc/nginx/sites-enabled/default
sudo nginx -t && sudo systemctl restart nginx

# 10. Done! Visit http://<YOUR_PUBLIC_IP>/ui
```

---

> [!TIP]
> **Estimated costs** for `t3.large` (8 GB RAM): ~$0.0832/hr → ~$60/month (on-demand). Use **Reserved Instances** or **Savings Plans** to cut costs by 30-60%. For testing, `t3.medium` at ~$30/month may suffice.
