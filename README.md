# Site Monitor 👁️

Get instant notifications when any website changes. Never miss price drops, job postings, or important updates.

## Features

- **Smart change detection** - Ignores noise, detects real changes
- **Multiple notifications** - Email, Telegram, console alerts  
- **CSS selector targeting** - Watch specific page sections
- **Change history** - SQLite database tracks all changes
- **Visual diffs** - See exactly what changed
- **Continuous monitoring** - Configurable check intervals

## Quick Start

```bash
pip install -r requirements.txt

# Monitor a single URL
python site_monitor.py --url https://example.com/jobs --email you@email.com

# Watch specific page section
python site_monitor.py --url https://store.com/product --selector ".price" --name "Product Price"

# Continuous monitoring with config
python site_monitor.py --config monitors.json --continuous
```

## Configuration

`monitors.json`:
```json
{
  "monitors": [
    {
      "url": "https://example.com/jobs",
      "name": "Job Listings",
      "selector": ".job-list"
    },
    {
      "url": "https://competitor.com/pricing",
      "name": "Competitor Pricing"
    }
  ],
  "email": {
    "enabled": true,
    "smtp_host": "smtp.gmail.com",
    "smtp_port": 587,
    "username": "your@gmail.com",
    "password": "your-app-password",
    "to_email": "your@gmail.com"
  },
  "check_interval": 300
}
```

## Use Cases

- **E-commerce** - Price monitoring, stock alerts
- **Job hunting** - New job postings
- **Competitors** - Website changes, new content
- **News** - Breaking news from specific sources
- **Real estate** - New listings, price changes

Built for reliability. Never miss what matters. 🤙
