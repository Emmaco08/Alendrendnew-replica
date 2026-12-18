"""
PSG Global Media — Brevo Transactional Email Engine & BBC-Grade HTML Email Templates.

Uses Brevo REST API v3 (https://api.brevo.com/v3/smtp/email) directly with zero heavy SDKs
for ultra-fast serverless cold-start performance on Vercel.

Easy Domain Migration:
  - Authenticated live on `psgglobalmedia.com.ng` (`newsroom@psgglobalmedia.com.ng`).
  - Sender email, display name, reply-to, and Brevo Contact List ID can be updated anytime in
    /admin/settings with zero redeploy needed.
"""

import html
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

BREVO_SMTP_URL = 'https://api.brevo.com/v3/smtp/email'
BREVO_CONTACTS_URL = 'https://api.brevo.com/v3/contacts'

TOPIC_LABELS = {
    'breaking': 'Breaking Alerts',
    'nigeria': 'Nigeria & Politics',
    'business': 'Business & Markets',
    'world': 'World & Africa',
    'sports': 'Sports',
    'technology': 'Technology & AI',
    'entertainment': 'Entertainment & Culture',
}


def resolve_brevo_config(settings: dict | None = None) -> dict:
    """Resolve active Brevo API key, sender email, sender name, reply-to, list ID, and site identity."""
    s = settings or {}
    api_key = (s.get('brevo_api_key') or '').strip() or (os.getenv('BREVO_API_KEY') or '').strip()
    sender_email = (
        (s.get('brevo_sender_email') or '').strip()
        or (os.getenv('BREVO_SENDER_EMAIL') or '').strip()
        or 'newsroom@psgglobalmedia.com.ng'
    )
    sender_name = (
        (s.get('brevo_sender_name') or '').strip()
        or (os.getenv('BREVO_SENDER_NAME') or '').strip()
        or (s.get('site_name') or 'PSG Global Media').strip()
    )
    reply_to = (
        (s.get('brevo_reply_to') or '').strip()
        or (s.get('email') or 'psgglobalworldltd@gmail.com').strip()
    )
    raw_list_id = (s.get('brevo_list_id') or '').strip() or (os.getenv('BREVO_LIST_ID') or '').strip()
    try:
        list_id = int(raw_list_id) if raw_list_id else None
    except ValueError:
        list_id = None

    site_name = (s.get('site_name') or 'PSG Global Media').strip()
    site_domain = (s.get('custom_domain') or 'psgglobalmedia.com.ng').strip()
    live_base_url = (s.get('site_url') or os.getenv('SITE_URL') or 'https://www.psgglobalmedia.com.ng').rstrip('/')

    return {
        'api_key': api_key,
        'sender_email': sender_email,
        'sender_name': sender_name,
        'reply_to': reply_to,
        'list_id': list_id,
        'site_name': site_name,
        'site_domain': site_domain,
        'site_url': live_base_url,
        'phone_primary': (s.get('phone_primary') or '+234 814 826 1585').strip(),
        'email': (s.get('email') or 'psgglobalworldltd@gmail.com').strip(),
    }


def _e(text) -> str:
    return html.escape(str(text or ''), quote=True)


def _bbc_email_shell(
    *,
    preheader: str,
    body_html: str,
    cfg: dict,
    unsubscribe_url: str | None = None,
) -> str:
    """Bulletproof table-based BBC monochrome HTML email wrapper (Gmail/Outlook/Apple Mail safe)."""
    site_name = _e(cfg['site_name'])
    site_domain = _e(cfg['site_domain'])
    site_url = _e(cfg['site_url'])
    contact_email = _e(cfg['email'])
    year = datetime.now(timezone.utc).year

    unsub_block = ''
    if unsubscribe_url:
        unsub_block = (
            f' &nbsp;&middot;&nbsp; '
            f'<a href="{_e(unsubscribe_url)}" style="color:#545658;text-decoration:underline;">Unsubscribe</a>'
        )

    today_str = datetime.now(timezone.utc).strftime('%d %B %Y')
    logo_url = f"{site_url}/static/images/apple-touch-icon.png"

    return f"""<!DOCTYPE html>
<html lang="en" xmlns="http://www.w3.org/1999/xhtml">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <meta name="color-scheme" content="light">
  <meta name="supported-color-schemes" content="light">
  <title>{site_name}</title>
</head>
<body style="margin:0;padding:0;background-color:#F2F3F5;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;-webkit-font-smoothing:antialiased;color:#000000;">
  <div style="display:none;max-height:0;overflow:hidden;opacity:0;mso-hide:all;">{_e(preheader)}&nbsp;&zwnj;&nbsp;&zwnj;&nbsp;&zwnj;</div>

  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="background-color:#F2F3F5;padding:24px 12px;">
    <tr>
      <td align="center">
        <table role="presentation" width="600" cellspacing="0" cellpadding="0" border="0" style="max-width:600px;width:100%;background-color:#FFFFFF;border:1px solid #DCDFE4;">

          <!-- BBC Editorial Red Top Accent Bar -->
          <tr>
            <td height="4" style="background-color:#BB1919;font-size:0;line-height:0;">&nbsp;</td>
          </tr>

          <!-- BBC-Exact Monochrome Masthead with Official PSG Logo + [P][S][G] Tiles -->
          <tr>
            <td style="background-color:#000000;padding:18px 28px;">
              <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0">
                <tr>
                  <td align="left" valign="middle">
                    <a href="{site_url}" style="text-decoration:none;display:inline-block;">
                      <table role="presentation" cellspacing="0" cellpadding="0" border="0" style="display:inline-table;vertical-align:middle;">
                        <tr>
                          <td valign="middle" style="padding-right:10px;">
                            <img src="{logo_url}" width="32" height="32" alt="PSG" style="display:block;width:32px;height:32px;border:1px solid #333333;background:#000000;">
                          </td>
                          <td width="26" height="26" align="center" valign="middle" style="background-color:#FFFFFF;color:#000000;font-family:Arial,Helvetica,sans-serif;font-size:16px;font-weight:900;line-height:26px;">P</td>
                          <td width="3"></td>
                          <td width="26" height="26" align="center" valign="middle" style="background-color:#FFFFFF;color:#000000;font-family:Arial,Helvetica,sans-serif;font-size:16px;font-weight:900;line-height:26px;">S</td>
                          <td width="3"></td>
                          <td width="26" height="26" align="center" valign="middle" style="background-color:#FFFFFF;color:#000000;font-family:Arial,Helvetica,sans-serif;font-size:16px;font-weight:900;line-height:26px;">G</td>
                          <td width="10"></td>
                          <td valign="middle" style="color:#FFFFFF;font-family:Arial,Helvetica,sans-serif;font-size:12px;font-weight:800;letter-spacing:1.4px;text-transform:uppercase;">GLOBAL MEDIA</td>
                        </tr>
                      </table>
                    </a>
                  </td>
                  <td align="right" valign="middle" style="color:#B4B8BE;font-size:11px;font-weight:600;letter-spacing:0.6px;text-transform:uppercase;">
                    {today_str}
                  </td>
                </tr>
              </table>
            </td>
          </tr>

          <!-- Subtle BBC Desk Sub-Bar -->
          <tr>
            <td style="background-color:#141517;padding:8px 28px;border-bottom:1px solid #26292E;">
              <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0">
                <tr>
                  <td align="left" style="font-size:11px;font-weight:700;letter-spacing:0.8px;text-transform:uppercase;color:#FFFFFF;">
                    <a href="{site_url}/category/news" style="color:#FFFFFF;text-decoration:none;margin-right:14px;">News</a>
                    <a href="{site_url}/category/business" style="color:#C4C7CB;text-decoration:none;margin-right:14px;">Business</a>
                    <a href="{site_url}/category/world" style="color:#C4C7CB;text-decoration:none;margin-right:14px;">World</a>
                    <a href="{site_url}/category/sports" style="color:#C4C7CB;text-decoration:none;">Sports</a>
                  </td>
                  <td align="right" style="font-size:11px;font-weight:600;color:#9DA1A8;">
                    {site_domain}
                  </td>
                </tr>
              </table>
            </td>
          </tr>

          <!-- Main Email Body -->
          <tr>
            <td style="padding:32px 28px 28px 28px;background-color:#FFFFFF;">
              {body_html}
            </td>
          </tr>

          <!-- BBC Monochrome Footer -->
          <tr>
            <td style="padding:22px 28px;background-color:#F6F6F6;border-top:2px solid #000000;font-size:12px;line-height:1.65;color:#545658;">
              <p style="margin:0 0 6px 0;font-weight:800;color:#000000;letter-spacing:0.2px;">{site_name} &middot; Independent Nigerian &amp; Global Journalism</p>
              <p style="margin:0 0 8px 0;">
                <a href="{site_url}" style="color:#000000;text-decoration:underline;font-weight:700;">Front Page</a>
                &nbsp;&middot;&nbsp;
                <a href="{site_url}/subscribe" style="color:#000000;text-decoration:underline;font-weight:600;">Newsletters</a>
                &nbsp;&middot;&nbsp;
                <a href="mailto:{contact_email}" style="color:#545658;text-decoration:underline;">{contact_email}</a>
                {unsub_block}
              </p>
              <p style="margin:0;font-size:11px;color:#76797C;">&copy; {year} {site_name} ({site_domain}). All rights reserved.</p>
            </td>
          </tr>

        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""


def render_otp_email(code: str, first_name: str | None, cfg: dict, purpose: str = 'login') -> tuple[str, str, str]:
    """Build (subject, html_content, text_content) for a 6-digit passwordless OTP verification email."""
    greeting = f"Hi {_e(first_name)}," if first_name else "Hello,"
    action_text = "create your account on" if purpose == 'register' else "sign in to"
    subject = f"{code} is your {cfg['site_name']} verification code"

    # Individual crisp BBC-style digit tiles for instant scannability
    digit_cells = []
    for idx, ch in enumerate(str(code).strip()):
        spacer = '<td width="8"></td>' if idx > 0 else ''
        digit_cells.append(
            f'{spacer}<td width="46" height="56" align="center" valign="middle" '
            f'style="background-color:#FFFFFF;border:2px solid #000000;'
            f'font-family:\'SFMono-Regular\',Consolas,\'Liberation Mono\',Menlo,monospace;'
            f'font-size:28px;font-weight:800;color:#000000;">{_e(ch)}</td>'
        )

    body = f"""
      <p style="margin:0 0 8px 0;font-size:11px;font-weight:800;letter-spacing:1.4px;text-transform:uppercase;color:#BB1919;">Account Security</p>
      <h1 style="margin:0 0 12px 0;font-family:Georgia,'Times New Roman',serif;font-size:28px;font-weight:700;line-height:1.18;color:#000000;">Your one-time sign-in code</h1>
      <p style="margin:0 0 24px 0;font-size:15px;line-height:1.6;color:#202224;">
        {greeting} enter the 6-digit verification code below to {action_text} <strong>{_e(cfg['site_name'])}</strong>. No password required.
      </p>

      <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="margin:0 0 24px 0;background-color:#F6F6F6;border:1px solid #E2E4E8;">
        <tr>
          <td align="center" style="padding:24px 12px;">
            <table role="presentation" cellspacing="0" cellpadding="0" border="0">
              <tr>{''.join(digit_cells)}</tr>
            </table>
          </td>
        </tr>
      </table>

      <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="border-left:4px solid #000000;background-color:#FAFAFA;margin:0 0 20px 0;">
        <tr>
          <td style="padding:12px 16px;font-size:13px;line-height:1.55;color:#3A3C3E;">
            <strong>Expires in 10 minutes.</strong> Never share this code with anyone. {_e(cfg['site_name'])} staff will never ask for your verification code.
          </td>
        </tr>
      </table>

      <p style="margin:0;font-size:13px;line-height:1.55;color:#545658;">
        If you didn't request this code, you can safely ignore this email &mdash; your account remains protected.
      </p>
    """
    html_out = _bbc_email_shell(
        preheader=f"Use code {code} to sign in to {cfg['site_name']} (expires in 10 minutes).",
        body_html=body,
        cfg=cfg,
    )
    text_out = (
        f"Your {cfg['site_name']} verification code is: {code}\n\n"
        f"Enter this 6-digit code to {action_text} {cfg['site_name']}. It expires in 10 minutes.\n"
        f"If you did not request this code, please ignore this email."
    )
    return subject, html_out, text_out


def render_welcome_subscriber_email(
    first_name: str | None,
    topics: list[str],
    unsubscribe_url: str,
    top_articles: list,
    cfg: dict,
    base_url: str | None = None,
) -> tuple[str, str, str]:
    """Build (subject, html_content, text_content) for the BBC-style Welcome Briefing email."""
    live_root = (base_url or cfg['site_url']).rstrip('/')
    greeting = f"Welcome, {_e(first_name)}" if first_name else f"Welcome to {_e(cfg['site_name'])}"
    subject = f"Welcome to {cfg['site_name']} — Your News Briefing is Live"

    topic_pills = ' &middot; '.join(_e(TOPIC_LABELS.get(t, t.title())) for t in (topics or ['breaking', 'nigeria', 'business']))

    stories_html = ''
    if top_articles:
        rows = []
        for art in top_articles[:4]:
            art_url = f"{live_root}/article/{art.slug}"
            cat_name = _e(art.category.name if getattr(art, 'category', None) else 'News')
            img_cell = ''
            if getattr(art, 'featured_image', None):
                img_cell = (
                    f'<td width="116" valign="top" style="padding-left:14px;">'
                    f'<a href="{_e(art_url)}" style="text-decoration:none;">'
                    f'<img src="{_e(art.featured_image)}" width="116" height="66" alt="" '
                    f'style="display:block;width:116px;height:66px;object-fit:cover;background:#141414;border:0;">'
                    f'</a></td>'
                )
            rows.append(f"""
              <tr>
                <td style="padding:14px 0;border-top:1px solid #E6E8EA;">
                  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0">
                    <tr>
                      <td valign="top">
                        <div style="font-size:11px;font-weight:700;text-transform:uppercase;letter-spacing:0.8px;color:#BB1919;margin-bottom:4px;">{cat_name}</div>
                        <a href="{_e(art_url)}" style="font-family:Georgia,'Times New Roman',serif;font-size:16px;font-weight:700;line-height:1.3;color:#000000;text-decoration:none;display:block;margin-bottom:4px;">{_e(art.title)}</a>
                        <div style="font-size:13px;line-height:1.45;color:#545658;">{_e(art.get_excerpt(110))}</div>
                      </td>
                      {img_cell}
                    </tr>
                  </table>
                </td>
              </tr>
            """)
        stories_html = f"""
          <div style="margin-top:26px;border-top:2px solid #000000;padding-top:12px;">
            <p style="margin:0 0 4px 0;font-size:12px;font-weight:800;letter-spacing:1px;text-transform:uppercase;color:#000000;">Today's Top Stories</p>
            <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0">
              {''.join(rows)}
            </table>
          </div>
        """

    body = f"""
      <p style="margin:0 0 8px 0;font-size:12px;font-weight:700;letter-spacing:1.2px;text-transform:uppercase;color:#BB1919;">Subscribed</p>
      <h1 style="margin:0 0 12px 0;font-family:Georgia,'Times New Roman',serif;font-size:28px;font-weight:700;line-height:1.2;color:#000000;">{greeting}</h1>
      <p style="margin:0 0 18px 0;font-size:15px;line-height:1.65;color:#202224;">
        Thank you for subscribing to <strong>{_e(cfg['site_name'])}</strong>. You are now on our priority briefing list for authoritative breaking news, Nigerian national coverage, business, sports, and global developments.
      </p>

      <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="background-color:#F6F6F6;border:1px solid #E6E8EA;margin:0 0 22px 0;">
        <tr>
          <td style="padding:14px 18px;">
            <div style="font-size:11px;font-weight:700;text-transform:uppercase;letter-spacing:0.9px;color:#545658;margin-bottom:4px;">Your Selected Briefings</div>
            <div style="font-size:14px;font-weight:700;color:#000000;">{topic_pills}</div>
          </td>
        </tr>
      </table>

      <table role="presentation" cellspacing="0" cellpadding="0" border="0">
        <tr>
          <td style="background-color:#000000;">
            <a href="{_e(live_root)}" style="display:inline-block;padding:13px 24px;font-size:14px;font-weight:700;color:#FFFFFF;text-decoration:none;letter-spacing:0.3px;">Read Today's Front Page &rarr;</a>
          </td>
        </tr>
      </table>

      {stories_html}
    """
    html_out = _bbc_email_shell(
        preheader=f"You're subscribed to {cfg['site_name']} breaking news & daily briefings.",
        body_html=body,
        cfg=cfg,
        unsubscribe_url=unsubscribe_url,
    )
    text_out = (
        f"{greeting}!\n\n"
        f"You are now subscribed to {cfg['site_name']}.\n"
        f"Read today's top stories: {live_root}\n"
        f"Unsubscribe anytime: {unsubscribe_url}"
    )
    return subject, html_out, text_out


def render_newsletter_briefing_email(
    subject_line: str,
    intro_note: str,
    articles: list,
    first_name: str | None,
    unsubscribe_url: str,
    cfg: dict,
    base_url: str | None = None,
) -> tuple[str, str, str]:
    """Build a BBC-grade Daily / Breaking News Briefing edition HTML email."""
    live_root = (base_url or cfg['site_url']).rstrip('/')
    today_label = datetime.now(timezone.utc).strftime('%A, %d %B %Y')
    greeting = f"Good day {_e(first_name)}," if first_name else "Good day,"

    lead_html = ''
    rest_rows = []
    if articles:
        lead = articles[0]
        lead_url = f"{live_root}/article/{lead.slug}"
        lead_cat = _e(lead.category.name if getattr(lead, 'category', None) else 'Top Story')
        lead_img = ''
        if getattr(lead, 'featured_image', None):
            lead_img = (
                f'<a href="{_e(lead_url)}" style="display:block;margin-bottom:14px;text-decoration:none;">'
                f'<img src="{_e(lead.featured_image)}" width="544" alt="{_e(lead.title)}" '
                f'style="display:block;width:100%;max-width:544px;height:auto;background:#141414;border:0;">'
                f'</a>'
            )
        lead_html = f"""
          <div style="margin:20px 0 24px 0;padding-bottom:22px;border-bottom:2px solid #000000;">
            {lead_img}
            <div style="font-size:11px;font-weight:800;letter-spacing:1px;text-transform:uppercase;color:#BB1919;margin-bottom:6px;">{lead_cat}</div>
            <a href="{_e(lead_url)}" style="font-family:Georgia,'Times New Roman',serif;font-size:24px;font-weight:700;line-height:1.22;color:#000000;text-decoration:none;display:block;margin-bottom:8px;">{_e(lead.title)}</a>
            <p style="margin:0 0 14px 0;font-size:15px;line-height:1.6;color:#3A3C3E;">{_e(lead.get_excerpt(185))}</p>
            <a href="{_e(lead_url)}" style="display:inline-block;padding:10px 18px;background-color:#000000;color:#FFFFFF;font-size:13px;font-weight:700;text-decoration:none;">Read Full Story &rarr;</a>
          </div>
        """

        for art in articles[1:7]:
            art_url = f"{live_root}/article/{art.slug}"
            cat_name = _e(art.category.name if getattr(art, 'category', None) else 'News')
            img_cell = ''
            if getattr(art, 'featured_image', None):
                img_cell = (
                    f'<td width="124" valign="top" style="padding-left:14px;">'
                    f'<a href="{_e(art_url)}" style="text-decoration:none;">'
                    f'<img src="{_e(art.featured_image)}" width="124" height="70" alt="" '
                    f'style="display:block;width:124px;height:70px;object-fit:cover;background:#141414;border:0;">'
                    f'</a></td>'
                )
            rest_rows.append(f"""
              <tr>
                <td style="padding:14px 0;border-bottom:1px solid #E6E8EA;">
                  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0">
                    <tr>
                      <td valign="top">
                        <div style="font-size:11px;font-weight:700;letter-spacing:0.8px;text-transform:uppercase;color:#545658;margin-bottom:4px;">{cat_name}</div>
                        <a href="{_e(art_url)}" style="font-family:Georgia,'Times New Roman',serif;font-size:16px;font-weight:700;line-height:1.3;color:#000000;text-decoration:none;display:block;margin-bottom:4px;">{_e(art.title)}</a>
                        <div style="font-size:13px;line-height:1.45;color:#545658;">{_e(art.get_excerpt(115))}</div>
                      </td>
                      {img_cell}
                    </tr>
                  </table>
                </td>
              </tr>
            """)

    body = f"""
      <p style="margin:0 0 6px 0;font-size:11px;font-weight:700;letter-spacing:1.2px;text-transform:uppercase;color:#545658;">{today_label} &middot; Daily Briefing</p>
      <h1 style="margin:0 0 12px 0;font-family:Georgia,'Times New Roman',serif;font-size:26px;font-weight:700;line-height:1.2;color:#000000;">{_e(subject_line)}</h1>
      <p style="margin:0;font-size:15px;line-height:1.6;color:#202224;">{greeting} {_e(intro_note or 'Here are the key stories shaping Nigeria and the world right now.')}</p>
      {lead_html}
      <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0">
        {''.join(rest_rows)}
      </table>
    """
    html_out = _bbc_email_shell(
        preheader=intro_note or f"{cfg['site_name']} Daily News Briefing — {today_label}",
        body_html=body,
        cfg=cfg,
        unsubscribe_url=unsubscribe_url,
    )
    plain_lines = [subject_line, "", intro_note or "Top stories from PSG Global Media:", ""]
    for art in articles[:7]:
        plain_lines.append(f"- {art.title}: {live_root}/article/{art.slug}")
    plain_lines.append(f"\nUnsubscribe: {unsubscribe_url}")
    return subject_line, html_out, "\n".join(plain_lines)


def render_test_email(recipient_email: str, cfg: dict) -> tuple[str, str, str]:
    """Build a crisp Brevo configuration verification receipt email."""
    now_str = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
    subject = f"{cfg['site_name']} — Brevo Email Delivery Verified"
    body = f"""
      <p style="margin:0 0 8px 0;font-size:12px;font-weight:700;letter-spacing:1.2px;text-transform:uppercase;color:#059669;">Delivery Verified</p>
      <h1 style="margin:0 0 14px 0;font-family:Georgia,'Times New Roman',serif;font-size:24px;font-weight:700;line-height:1.2;color:#000000;">Brevo Transactional Email is Active</h1>
      <p style="margin:0 0 18px 0;font-size:15px;line-height:1.6;color:#202224;">
        Your <strong>{_e(cfg['site_name'])}</strong> OTP sign-in and newsletter system successfully connected to Brevo and delivered this test message to <strong>{_e(recipient_email)}</strong>.
      </p>
      <table role="presentation" width="100%" cellspacing="0" cellpadding="0" border="0" style="background:#F6F6F6;border:1px solid #E6E8EA;font-size:13px;">
        <tr><td style="padding:10px 14px;border-bottom:1px solid #E6E8EA;"><strong>Sender:</strong> {_e(cfg['sender_name'])} &lt;{_e(cfg['sender_email'])}&gt;</td></tr>
        <tr><td style="padding:10px 14px;border-bottom:1px solid #E6E8EA;"><strong>Reply-To:</strong> {_e(cfg['reply_to'])}</td></tr>
        <tr><td style="padding:10px 14px;border-bottom:1px solid #E6E8EA;"><strong>Active Domain:</strong> {_e(cfg['site_domain'])}</td></tr>
        <tr><td style="padding:10px 14px;"><strong>Timestamp:</strong> {now_str}</td></tr>
      </table>
    """
    html_out = _bbc_email_shell(
        preheader=f"Brevo email delivery verified for {cfg['site_name']}.",
        body_html=body,
        cfg=cfg,
    )
    return subject, html_out, f"Brevo email delivery verified for {cfg['site_name']} ({now_str})."


def send_brevo_email(
    *,
    to_email: str,
    to_name: str | None = None,
    subject: str,
    html_content: str,
    text_content: str | None = None,
    settings: dict | None = None,
    tags: list[str] | None = None,
) -> dict:
    """Send a single transactional email via Brevo REST API v3."""
    cfg = resolve_brevo_config(settings)
    if not cfg['api_key']:
        return {
            'ok': False,
            'error': 'Brevo API key is not configured yet. Add BREVO_API_KEY in Vercel or Admin > Site Settings.',
        }

    recipient = {'email': to_email.strip()}
    if to_name and to_name.strip():
        recipient['name'] = to_name.strip()[:120]

    payload = {
        'sender': {
            'name': cfg['sender_name'],
            'email': cfg['sender_email'],
        },
        'to': [recipient],
        'replyTo': {
            'email': cfg['reply_to'],
            'name': cfg['sender_name'],
        },
        'subject': subject,
        'htmlContent': html_content,
    }
    if text_content:
        payload['textContent'] = text_content
    if tags:
        payload['tags'] = tags

    req = urllib.request.Request(
        BREVO_SMTP_URL,
        data=json.dumps(payload).encode('utf-8'),
        headers={
            'accept': 'application/json',
            'content-type': 'application/json',
            'api-key': cfg['api_key'],
        },
        method='POST',
    )
    try:
        with urllib.request.urlopen(req, timeout=12) as resp:
            raw = resp.read().decode('utf-8', errors='ignore')
            data = json.loads(raw) if raw else {}
            return {'ok': True, 'message_id': data.get('messageId', '')}
    except urllib.error.HTTPError as e:
        err_body = ''
        try:
            err_body = e.read().decode('utf-8', errors='ignore')[:260]
        except Exception:
            pass
        return {'ok': False, 'error': f'Brevo HTTP {e.code}: {err_body or e.reason}'}
    except Exception as e:
        return {'ok': False, 'error': f'Email network error: {str(e)[:180]}'}


def sync_brevo_contact(
    email: str,
    first_name: str | None = None,
    settings: dict | None = None,
    topics: list[str] | str | None = None,
    source: str | None = None,
) -> None:
    """Best-effort upsert of a subscriber into Brevo Contacts CRM & dedicated Subscribers list."""
    cfg = resolve_brevo_config(settings)
    if not cfg['api_key']:
        return
    payload = {
        'email': email.strip().lower(),
        'updateEnabled': True,
    }
    attrs = {}
    if first_name and first_name.strip():
        attrs['FIRSTNAME'] = first_name.strip()[:120]
    if topics:
        if isinstance(topics, list):
            attrs['TOPICS'] = ', '.join(str(t).strip() for t in topics if str(t).strip())[:250]
        else:
            attrs['TOPICS'] = str(topics).strip()[:250]
    if source and str(source).strip():
        attrs['SOURCE'] = str(source).strip()[:60]
    if attrs:
        payload['attributes'] = attrs
    if cfg.get('list_id'):
        payload['listIds'] = [int(cfg['list_id'])]

    req = urllib.request.Request(
        BREVO_CONTACTS_URL,
        data=json.dumps(payload).encode('utf-8'),
        headers={
            'accept': 'application/json',
            'content-type': 'application/json',
            'api-key': cfg['api_key'],
        },
        method='POST',
    )
    try:
        with urllib.request.urlopen(req, timeout=6) as resp:
            resp.read()
    except Exception:
        pass


def unsubscribe_brevo_contact(email: str, settings: dict | None = None) -> None:
    """Best-effort unlink of an unsubscribed reader from the Brevo Subscribers list."""
    cfg = resolve_brevo_config(settings)
    if not cfg['api_key'] or not cfg.get('list_id'):
        return
    ident = urllib.parse.quote(email.strip().lower(), safe='')
    payload = {'unlinkListIds': [int(cfg['list_id'])]}
    req = urllib.request.Request(
        f'{BREVO_CONTACTS_URL}/{ident}',
        data=json.dumps(payload).encode('utf-8'),
        headers={
            'accept': 'application/json',
            'content-type': 'application/json',
            'api-key': cfg['api_key'],
        },
        method='PUT',
    )
    try:
        with urllib.request.urlopen(req, timeout=6) as resp:
            resp.read()
    except Exception:
        pass
