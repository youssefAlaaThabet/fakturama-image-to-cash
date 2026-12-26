# Walkthrough

Annotated screenshots of one complete run on Windows with the sample image, starting from an empty database. The bot creates them during the run. Red boxes mark the values it has just checked.

A [recording](recording.mp4) shows the same order on the Linux test system, at three times real speed.

## 1. New Order: date, reference, Net and With VAT


![New Order: date, reference, Net and With VAT](screenshots/01.png)

## 2. The Debtor does not exist yet

The Order's own selector is the existence check.

![The Debtor does not exist yet](screenshots/02.png)

## 3. Payment method created

Bank Transfer with the payment code Credit transfer.

![Payment method created](screenshots/03.png)

## 4. Debtor: main address, Invoice role

The small marker at E-Mail is Fakturama rejecting the `.test` address. The bot reports this as a warning.

![Debtor: main address, Invoice role](screenshots/04.png)

## 5. Debtor: second address, Delivery role

Created only because the delivery address differs.

![Debtor: second address, Delivery role](screenshots/05.png)

## 6. New Debtor selected from the open Order

![New Debtor selected from the open Order](screenshots/06.png)

## 7. VAT 19% created

![VAT 19% created](screenshots/07.png)

## 8. Product created

Gross price 297.50, calculated from 250.00 net plus 19 %.

![Product created](screenshots/08.png)

## 9. First line complete

2 × 250.00 less 10 % is 450.00.

![First line complete](screenshots/09.png)

## 10. Order equals the image

Both lines, zero discount and shipping, 570.00 / 108.30 / 678.30.

![Order equals the image](screenshots/10.png)

## 11. Order saved and listed as open

![Order saved and listed as open](screenshots/11.png)

## 12. Linked Invoice carries the Order's data

Opened with the follow-up button inside the Order.

![Linked Invoice carries the Order's data](screenshots/12.png)

## 13. Payment recorded

Paid, Bank Transfer, 18 July 2026, full value.

![Payment recorded](screenshots/13.png)

## 14. Invoice saved and listed as paid

![Invoice saved and listed as paid](screenshots/14.png)
