#!/usr/bin/env python3
"""Fetch unread emails from IMAP accounts, save as JSON files.

Supports multiple accounts configured in ~/.hermes/mail-monitor/accounts.json.
Authorization codes read from /tmp/app-pass (one per line, same order as accounts).

For 163/126 mail: set "id_command": true in accounts.json.
"""

import imaplib
import email
import json
import os
import sys
import re
from datetime import datetime
from email.header import decode_header

CONFIG_FILE = os.path.expanduser("~/.hermes/mail-monitor/accounts.json")
OUTPUT_DIR = os.path.expanduser("~/.hermes/mail-inbox")
LAST_UID_DIR = os.path.expanduser("~/.hermes/mail-monitor")
PASS_FILE = os.path.expanduser("~/.hermes/mail-monitor/.passwords")

# 163/126 邮箱强制要求发送 ID 命令
imaplib.Commands['ID'] = ('AUTH',)


def decode_mime(s):
    if s is None:
        return ""
    parts = decode_header(s)
    result = []
    for text, charset in parts:
        if isinstance(text, bytes):
            try:
                result.append(text.decode(charset or "utf-8", errors="replace"))
            except LookupError:
                result.append(text.decode("utf-8", errors="replace"))
        else:
            result.append(text)
    return "".join(result)


def extract_body(msg):
    if msg.is_multipart():
        plain_parts = []
        html_parts = []
        for part in msg.walk():
            ctype = part.get_content_type()
            payload = part.get_payload(decode=True)
            if payload is None:
                continue
            charset = part.get_content_charset() or "utf-8"
            try:
                text = payload.decode(charset, errors="replace")
            except (LookupError, UnicodeDecodeError):
                text = payload.decode("utf-8", errors="replace")
            if ctype == "text/plain":
                plain_parts.append(text)
            elif ctype == "text/html":
                html_parts.append(text)
        if plain_parts:
            return "\n".join(plain_parts)
        if html_parts:
            return _strip_html("\n".join(html_parts))
        return ""
    else:
        payload = msg.get_payload(decode=True)
        if payload is None:
            return ""
        charset = msg.get_content_charset() or "utf-8"
        try:
            text = payload.decode(charset, errors="replace")
        except (LookupError, UnicodeDecodeError):
            text = payload.decode("utf-8", errors="replace")
        if msg.get_content_type() == "text/html":
            return _strip_html(text)
        return text


def _strip_html(html):
    text = re.sub(r'<style[^>]*>.*?</style>', '', html, flags=re.DOTALL | re.I)
    text = re.sub(r'<script[^>]*>.*?</script>', '', text, flags=re.DOTALL | re.I)
    text = re.sub(r'<br\s*/?>', '\n', text, flags=re.I)
    text = re.sub(r'</p>', '\n', text, flags=re.I)
    text = re.sub(r'</div>', '\n', text, flags=re.I)
    text = re.sub(r'<[^>]+>', '', text)
    text = re.sub(r'&nbsp;', ' ', text)
    text = re.sub(r'&amp;', '&', text)
    text = re.sub(r'&lt;', '<', text)
    text = re.sub(r'&gt;', '>', text)
    text = re.sub(r'\n\s*\n', '\n\n', text)
    return text.strip()


def extract_links(text):
    url_pattern = re.compile(r'https?://[^\s<>"\')\]}>]+')
    urls = url_pattern.findall(text)
    return [u.rstrip(".,;:!?)") for u in urls]


def load_accounts():
    if not os.path.exists(CONFIG_FILE):
        print("ERROR: accounts.json not found", file=sys.stderr)
        sys.exit(1)
    with open(CONFIG_FILE) as f:
        return json.load(f)


def load_passwords(accounts):
    if not os.path.exists(PASS_FILE):
        print("ERROR: /tmp/app-pass not found", file=sys.stderr)
        sys.exit(1)
    with open(PASS_FILE) as f:
        passwords = [l.strip() for l in f.readlines() if l.strip()]
    if len(passwords) < len(accounts):
        print(f"ERROR: {len(accounts)} accounts but only {len(passwords)} passwords in /tmp/app-pass",
              file=sys.stderr)
        sys.exit(1)
    return passwords


def _process_folder(mail, folder_name, tag, folder_label, last_uid_file):
    """Process unread emails from a single IMAP folder."""
    last_uid = 0
    if os.path.exists(last_uid_file):
        with open(last_uid_file) as f:
            last_uid = int(f.read().strip() or 0)

    status, data = mail.select(folder_name)
    if status != "OK":
        return [], 0  # folder not available, skip silently

    status, data = mail.uid("search", None, "UNSEEN")
    if status != "OK":
        return [], 0

    uid_list = data[0].split()
    if not uid_list:
        return [], 0

    today = datetime.now().strftime("%Y-%m-%d")
    out_dir = os.path.join(OUTPUT_DIR, today)
    os.makedirs(out_dir, exist_ok=True)

    new_emails = []
    max_uid = last_uid

    for uid_bytes in uid_list:
        uid = int(uid_bytes)
        max_uid = max(max_uid, uid)
        if uid <= last_uid:
            continue

        status, msg_data = mail.uid("fetch", uid_bytes, "(RFC822)")
        if status != "OK":
            continue

        raw = msg_data[0][1]
        msg = email.message_from_bytes(raw)
        body = extract_body(msg)

        email_data = {
            "uid": uid,
            "from": decode_mime(msg.get("From", "")),
            "to": decode_mime(msg.get("To", "")),
            "subject": decode_mime(msg.get("Subject", "")),
            "date": msg.get("Date", ""),
            "body": body,
            "links": extract_links(body),
            "source": tag,
            "folder": folder_label,
            "fetched_at": datetime.now().isoformat(),
        }

        fname = os.path.join(out_dir, f"uid_{uid}.json")
        with open(fname, "w", encoding="utf-8") as f:
            json.dump(email_data, f, ensure_ascii=False, indent=2)

        new_emails.append(email_data)

    with open(last_uid_file, "w") as f:
        f.write(str(max_uid))

    return new_emails, max_uid


def process_account(account, password, index):
    imap_host = account["imap_host"]
    imap_port = account.get("imap_port", 993)
    tag = account.get("tag", f"account{index}")
    need_id = account.get("id_command", False)
    spam_folder = account.get("spam_folder", None)

    mail = imaplib.IMAP4_SSL(imap_host, imap_port)
    mail.login(account["email"], password)

    if need_id:
        mail._simple_command('ID', '("name" "hermes" "version" "1.0" "vendor" "python")')

    all_new = []

    # 1. Process INBOX
    inbox_uid_file = os.path.join(LAST_UID_DIR, f".last_uid_{tag}")
    inbox_emails, _ = _process_folder(mail, "INBOX", tag, "inbox", inbox_uid_file)
    all_new.extend(inbox_emails)

    # 2. Process spam folder (if configured)
    if spam_folder:
        spam_uid_file = os.path.join(LAST_UID_DIR, f".last_uid_{tag}_spam")
        spam_emails, _ = _process_folder(mail, spam_folder, tag, "spam", spam_uid_file)
        all_new.extend(spam_emails)

    mail.logout()
    return all_new


def main():
    accounts = load_accounts()
    passwords = load_passwords(accounts)

    total_new = 0
    for i, (account, password) in enumerate(zip(accounts, passwords)):
        try:
            new_emails = process_account(account, password, i)
            tag = account.get("tag", f"account{i}")
            if new_emails:
                print(f"[{tag}] +{len(new_emails)} 封新邮件:")
                for e in new_emails:
                    print(f"  {e['subject'][:60]} — {e['from']}")
                total_new += len(new_emails)
        except Exception as e:
            tag = account.get("tag", f"account{i}")
            print(f"[{tag}] 错误: {e}", file=sys.stderr)

    if total_new == 0:
        print("0|No new unread emails.")
    else:
        print(f"{total_new}|共 {total_new} 封新邮件")


if __name__ == "__main__":
    main()
