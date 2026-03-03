#!/usr/bin/env python3
"""
Site Monitor - Get notified when a website changes

Monitor any website or page for changes and receive instant notifications.
Perfect for tracking product prices, job listings, news, competitors, etc.

Usage:
    python site_monitor.py --url https://example.com --email you@email.com
    python site_monitor.py --config monitors.json --continuous
"""

import argparse
import hashlib
import json
import smtplib
import time
import sqlite3
import logging
from datetime import datetime
from pathlib import Path
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import requests
from bs4 import BeautifulSoup
import difflib


class SiteMonitor:
    def __init__(self, config_file=None):
        self.config = self.load_config(config_file)
        self.db_path = Path("site_monitor.db")
        self.init_database()
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (compatible; SiteMonitor/1.0)'
        })

    def load_config(self, config_file):
        if config_file and Path(config_file).exists():
            with open(config_file) as f:
                return json.load(f)
        return {
            "monitors": [],
            "email": {
                "enabled": False,
                "smtp_host": "smtp.gmail.com",
                "smtp_port": 587,
                "username": "",
                "password": "",
                "to_email": ""
            },
            "telegram": {
                "enabled": False,
                "bot_token": "",
                "chat_id": ""
            },
            "check_interval": 300
        }

    def init_database(self):
        conn = sqlite3.connect(self.db_path)
        conn.execute('''
            CREATE TABLE IF NOT EXISTS snapshots (
                url TEXT,
                content_hash TEXT,
                content TEXT,
                checked_at TEXT,
                changed INTEGER DEFAULT 0,
                PRIMARY KEY (url, checked_at)
            )
        ''')
        conn.execute('''
            CREATE TABLE IF NOT EXISTS monitors (
                url TEXT PRIMARY KEY,
                name TEXT,
                selector TEXT,
                last_hash TEXT,
                last_checked TEXT,
                change_count INTEGER DEFAULT 0
            )
        ''')
        conn.commit()
        conn.close()

    def fetch_content(self, url, selector=None):
        """Fetch and optionally filter content from URL"""
        try:
            response = self.session.get(url, timeout=15)
            response.raise_for_status()
            
            soup = BeautifulSoup(response.text, 'html.parser')
            
            # Remove noise elements
            for tag in soup(['script', 'style', 'nav', 'footer', 'header']):
                tag.decompose()
            
            if selector:
                element = soup.select_one(selector)
                content = element.get_text(strip=True) if element else soup.get_text(strip=True)
            else:
                content = soup.get_text(strip=True)
            
            # Clean up whitespace
            content = ' '.join(content.split())
            return content
            
        except Exception as e:
            logging.error(f"Error fetching {url}: {e}")
            return None

    def get_hash(self, content):
        return hashlib.md5(content.encode()).hexdigest()

    def get_last_snapshot(self, url):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.execute(
            'SELECT content_hash, content FROM snapshots WHERE url = ? ORDER BY checked_at DESC LIMIT 1',
            (url,)
        )
        row = cursor.fetchone()
        conn.close()
        return row

    def save_snapshot(self, url, content, changed=False):
        conn = sqlite3.connect(self.db_path)
        content_hash = self.get_hash(content)
        conn.execute(
            'INSERT INTO snapshots (url, content_hash, content, checked_at, changed) VALUES (?, ?, ?, ?, ?)',
            (url, content_hash, content[:10000], datetime.now().isoformat(), int(changed))
        )
        conn.execute(
            '''INSERT OR REPLACE INTO monitors (url, last_hash, last_checked)
               VALUES (?, ?, ?)
               ON CONFLICT(url) DO UPDATE SET
               last_hash=excluded.last_hash,
               last_checked=excluded.last_checked,
               change_count=change_count + ?''',
            (url, content_hash, datetime.now().isoformat(), int(changed))
        )
        conn.commit()
        conn.close()

    def get_diff(self, old_content, new_content):
        """Get a human-readable diff between old and new content"""
        old_lines = old_content.split('. ')
        new_lines = new_content.split('. ')
        
        diff = list(difflib.unified_diff(
            old_lines, new_lines,
            lineterm='',
            n=2
        ))
        
        return '\n'.join(diff[:50]) if diff else "Content changed (diff too large to display)"

    def notify_change(self, monitor, old_content, new_content):
        """Send change notification"""
        diff = self.get_diff(old_content, new_content)
        
        message = f"""
🔔 SITE CHANGE DETECTED!

📍 Monitor: {monitor.get('name', monitor['url'])}
🌐 URL: {monitor['url']}
⏰ Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}

📋 What changed:
{diff[:1000]}

🔗 View page: {monitor['url']}
        """.strip()
        
        print(f"\n{'='*50}")
        print(message)
        print('='*50)
        
        if self.config['email']['enabled']:
            self.send_email(monitor, message)
        
        if self.config['telegram']['enabled']:
            self.send_telegram(message)

    def send_email(self, monitor, message):
        email_cfg = self.config['email']
        try:
            msg = MIMEMultipart()
            msg['From'] = email_cfg['username']
            msg['To'] = email_cfg['to_email']
            msg['Subject'] = f"🔔 Change detected: {monitor.get('name', monitor['url'])}"
            msg.attach(MIMEText(message, 'plain'))
            
            server = smtplib.SMTP(email_cfg['smtp_host'], email_cfg['smtp_port'])
            server.starttls()
            server.login(email_cfg['username'], email_cfg['password'])
            server.send_message(msg)
            server.quit()
            print("✅ Email notification sent")
        except Exception as e:
            logging.error(f"Email error: {e}")

    def send_telegram(self, message):
        tg = self.config['telegram']
        try:
            url = f"https://api.telegram.org/bot{tg['bot_token']}/sendMessage"
            requests.post(url, json={'chat_id': tg['chat_id'], 'text': message[:4096]})
            print("✅ Telegram notification sent")
        except Exception as e:
            logging.error(f"Telegram error: {e}")

    def check_monitor(self, monitor):
        """Check a single monitor for changes"""
        url = monitor['url']
        selector = monitor.get('selector')
        
        print(f"  Checking: {monitor.get('name', url)}")
        
        content = self.fetch_content(url, selector)
        if not content:
            print(f"  ⚠️ Could not fetch content")
            return
        
        last = self.get_last_snapshot(url)
        
        if last is None:
            # First time checking
            self.save_snapshot(url, content)
            print(f"  📸 First snapshot saved ({len(content)} chars)")
        elif self.get_hash(content) != last[0]:
            # Content changed
            self.save_snapshot(url, content, changed=True)
            print(f"  🔔 CHANGED!")
            self.notify_change(monitor, last[1], content)
        else:
            print(f"  ✅ No change")

    def run(self, continuous=False):
        """Main monitoring loop"""
        monitors = self.config.get('monitors', [])
        
        if not monitors:
            print("⚠️ No monitors configured. Add URLs to monitors.json")
            return
        
        print(f"👁️ Site Monitor - Watching {len(monitors)} URLs")
        
        iteration = 0
        while True:
            iteration += 1
            print(f"\n🔍 Check #{iteration} - {datetime.now().strftime('%H:%M:%S')}")
            
            for monitor in monitors:
                try:
                    self.check_monitor(monitor)
                except Exception as e:
                    logging.error(f"Error checking {monitor.get('url', '?')}: {e}")
            
            if not continuous:
                break
            
            interval = self.config.get('check_interval', 300)
            print(f"\n💤 Next check in {interval}s...")
            time.sleep(interval)


def main():
    parser = argparse.ArgumentParser(description='Monitor websites for changes')
    parser.add_argument('--url', help='URL to monitor')
    parser.add_argument('--name', help='Name for this monitor')
    parser.add_argument('--selector', help='CSS selector to watch (optional)')
    parser.add_argument('--config', help='Config file path (monitors.json)')
    parser.add_argument('--continuous', action='store_true')
    parser.add_argument('--email', help='Email for notifications')
    args = parser.parse_args()
    
    monitor = SiteMonitor(args.config)
    
    if args.url:
        monitor.config['monitors'] = [{'url': args.url, 'name': args.name or args.url, 'selector': args.selector}]
    
    if args.email:
        monitor.config['email']['enabled'] = True
        monitor.config['email']['to_email'] = args.email
    
    monitor.run(continuous=args.continuous)


if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO)
    main()
