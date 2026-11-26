# Printing labels on a Niimbot

Thinginator prints a Thing's label straight to a Niimbot label printer from
the browser, over Bluetooth. Nothing goes through the server or Home
Assistant: the page draws each label and sends it to the printer itself
(with [niimbluelib](https://github.com/MultiMote/niimbluelib), MIT).

Where: the label page (a Thing's ⋮ → QR / label → Print label, a place's ⋮ →
Labels for everything inside, or the Things selection bar's Print labels) has
**Print on Niimbot** next to Print; the QR / label dialog has **Niimbot**.

## Requirements

- **Chrome or Edge** on a computer (Windows, macOS, Linux, ChromeOS) or on
  **Android**. They are the browsers with Web Bluetooth. iPhone and iPad
  (every browser there is Safari underneath), Firefox and Safari do not have
  it: the page says so instead of showing the button. Print the PDF there.
- **HTTPS.** Browsers allow Bluetooth only on a secure page (or `localhost`).
- **Close the NIIMBOT app** on the phone, or force-stop it. The printer takes
  one connection at a time, and the app keeps it while it is open: the
  printer then does not appear in the picker, or reports itself busy.
- Bluetooth on, and on Android the browser allowed to find nearby devices
  (Android asks the first time).
- Tested model: **D11_H** (300 dpi, 12 mm printhead). Other Niimbot models
  niimbluelib knows may work, untested.

## Printing

1. Open the labels, then **Print on Niimbot**.
2. **Connect**, pick the printer (`D11_H-…`) in the browser's list. It stays
   connected while the tab is open; the dialog shows its battery and a
   Disconnect.
3. Choose the labels (12 × 40 mm with gaps, T12×40, is the default; other
   12 mm rolls or a custom size), the density (1–5, 3 by default) and copies
   of each. These are kept on the device.
4. Check the preview: it is the printer's dots, one for one.
5. **Print**. A place's labels go out in one print, with progress and a Cancel.

The label holds the same QR code as the label page (the Thing's link, error
correction H where the modules stay three printer dots or more, M otherwise;
never smaller than two dots) and the label number beside it, with the name
above it when there is room.

## When it does not print

- *The printer is busy*: close the NIIMBOT app (or another tab printing).
- *The printer does not answer*: switch it on, bring it closer, close the
  NIIMBOT app, Disconnect and Connect again.
- *Cover open*, *out of labels*, *does not recognise these labels*: as said;
  check the roll sits in the printer with its RFID tag.
- Nothing in the picker: Bluetooth off, the browser not allowed nearby
  devices, or the NIIMBOT app holding the printer.
