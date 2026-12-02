"""Real SMTP smoke test; never logs credentials or test reset tokens."""
import os
import sys
from app import configure  # noqa F401
from app.services import send_email

def main():
    if not os.getenv('SMTP_HOST'):
        print('SMTP_HOST is not configured. Add your verified SMTP credentials to .env.');return 1
    recipient=input('Your email address for a delivery test: ').strip()
    if '@' not in recipient or '\n' in recipient or '\r' in recipient:
        print('Invalid recipient');return 1
    if send_email(recipient,'CEDA Innovate — email delivery test',
                  'This is a delivery test from your locally hosted CEDA Innovate application.'):
        print('SMTP accepted the message; check the recipient inbox and spam folder.');return 0
    print('SMTP could not send the message. Check host, port, encryption and provider credentials.');return 2
if __name__=='__main__':sys.exit(main())
