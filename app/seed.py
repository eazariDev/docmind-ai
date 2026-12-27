"""Demo seed data.

Clearly-labelled *sample* content for a fictional demo store, so the product
can be evaluated in 30 seconds with no setup. It is not a real client and
makes no claims about real customers. Disable with DOCMIND_DEMO_MODE=false.
"""

DEMO_WORKSPACE_ID = "demo"
DEMO_WORKSPACE_NAME = "Northwind Demo Store (sample data)"

DEMO_DOCUMENTS: list[tuple[str, str]] = [
    ("Returns & refunds policy",
     "Customers may return unused items within 30 days of delivery for a full "
     "refund to the original payment method. Refunds are processed within 5 "
     "business days after the returned item arrives at our warehouse. Items "
     "marked final sale cannot be returned. To start a return, open your order "
     "page and choose Request return; a prepaid shipping label is emailed to you. "
     "Damaged or defective items are replaced free of charge within 90 days."),
    ("Shipping & delivery",
     "Orders placed before 14:00 ship the same business day. Standard delivery "
     "takes 2 to 4 business days and is free for orders over 75 dollars; below "
     "that, standard shipping costs 6.95 dollars. Express delivery takes 1 to 2 "
     "business days and costs 14.95 dollars. We ship to all addresses in the "
     "country; international delivery takes 7 to 14 business days and duties "
     "may apply. Every order includes tracking by email and SMS."),
    ("Billing, invoices & payment methods",
     "We accept Visa, Mastercard, American Express, PayPal and bank transfer. "
     "Invoices are available in your account under Billing, and a PDF invoice "
     "is emailed after every payment. Business customers on the Growth plan "
     "can pay by monthly invoice with 14-day terms. Failed payments are "
     "retried automatically after 3 days; your subscription stays active "
     "during a 7-day grace period."),
    ("Account, password & privacy",
     "Reset your password from the sign-in page using Forgot password; the "
     "reset link is valid for 60 minutes. Enable two-factor authentication "
     "under Settings, Security for extra protection. We never sell personal "
     "data. You can export or delete your data at any time under Settings, "
     "Privacy; deletion completes within 30 days."),
]
