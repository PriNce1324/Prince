# Alumni Data Form — Aventus International School, Kot Sultan

*(formerly Allied School, Kot Sultan)*

Bilingual **English + Urdu** form that collects former-student details and saves
every submission straight into a Google Sheet.

---

## ⚠️ Your form already exists — here is how to add the Urdu

The spreadsheet already shows a live `Form Responses 1` tab, so the English form is
built and working. Do **not** run `createAlumniForm()` again — instead:

1. Open your script project (https://script.google.com/home → your project, or the
   `Extensions → Apps Script` route if you saved it near the sheet).
2. `Ctrl+A` to select all the old code, delete it, paste the new
   [`Code.gs`](Code.gs) in full, press **Save** 💾.
3. In the function dropdown choose **`addUrduToExistingForm`** and press **Run** ▶.
4. Approve permissions if Google asks again.

That rewrites each question title, help text, the description and the thank-you
message in both languages — **same live link, no lost responses, safe to run twice.**

If you would rather start over with a clean form: run `resetSetup()`, then
`createAlumniForm()`, and delete the old form from Drive.

---

## What exists

**Response spreadsheet** (live and receiving answers):

https://docs.google.com/spreadsheets/d/1dJql4UyKpzklKzaS-v7bX26JqaVh6fNMV6_nu-PgeNM/edit

**Form build script:** [`Code.gs`](Code.gs)

| Function | What it does |
|---|---|
| `createAlumniForm()` | Builds a brand-new bilingual form, links it to the sheet, formats it |
| `addUrduToExistingForm()` | Adds the Urdu text to the form that already exists |
| `resetSetup()` | Forgets the form so `createAlumniForm()` can build a fresh one |

> A Google Form cannot be created through the Drive/Sheets integration this workspace
> has, so the form is built by your own Google account with one copy-paste step.

---

## Create a form from scratch (only if you deleted the old one)

1. **https://script.google.com/home/projects/create**
2. Delete the sample `myFunction` code, paste all of [`Code.gs`](Code.gs), press **Save**.
3. Pick **`createAlumniForm`** → **Run**.
4. **Review permissions → your account → Advanced → Go to project (unsafe) → Allow.**
   Normal for your own scripts; it only lets the script build the form and write to
   your sheet.
5. **View → Execution log** shows the **LIVE LINK** (share this), the **EDIT LINK**
   (school only) and the response tab. Both links are also written into the
   spreadsheet's `Read Me` tab.

---

## How the bilingual questions look

Google Forms has no built-in language switcher, so each question carries both
languages on the same line — English first, then Urdu — and the help text gives the
Urdu version underneath.

| # | Question | اردو | Type | Required |
|---|----------|------|------|----------|
| 1 | Student name | طالب علم کا نام | Short answer | Yes |
| 2 | In which year were you a student here? | آپ یہاں کس سال کے طالب علم تھے؟ | Short answer | Yes |
| 3 | What are you doing now? | اب آپ کیا کر رہے ہیں؟ | Short answer | Yes |
| 4 | Current institute, university or organisation | موجودہ ادارہ، یونیورسٹی یا کمپنی | Short answer | No |
| 5 | Any achievement you are proud of? | کوئی ایسی کامیابی جس پر آپ کو فخر ہے؟ | Paragraph | No |
| 6 | Mobile number | موبائل نمبر | Short answer, checked | Yes |

On screen a question reads:

> **Student name / طالب علم کا نام**
> Your full name as it was written in the school register.
> اپنا پورا نام لکھیں جیسا اسکول کے رجسٹر میں درج تھا۔

The form title, the welcome description and the thank-you message are bilingual too.

**Mobile numbers** are accepted as `0300-1234567`, `03001234567`, `+923001234567`,
`00923001234567` or `923001234567`; anything else is refused with a bilingual
message, so the sheet only ever gets real numbers.

---

## Responses

Saved automatically to the `Form Responses 1` tab: timestamp + the six answers.

- The header row is frozen and the columns are widened so the achievement text is
  readable.
- Column headings are the question titles, and the tab is a Google *typed table*, so
  **the script never writes into row 1** — editing those header cells makes Sheets
  reject the whole operation. Rename them by hand in the UI if you prefer shorter
  names; new responses keep arriving underneath either way.

---

## Sharing tips

- The script opens the form to **“anyone with the link”**, so alumni without a Google
  account can still fill it.
- Put the live link in the school's WhatsApp groups and Facebook page.
- For posters, paste the live link into any free QR-code generator.
- Check the spreadsheet once a week; nothing needs copying by hand.

---

## If you would rather build the form by hand

**https://forms.new**, then for each row of the table above use
`English title / Urdu title` as the question text and add the Urdu help text below.
For the mobile number: ⋮ → **Response validation** → *Regular expression* →
`^(\+92|0092|92|0)?3[0-9]{2}[- ]?[0-9]{7}$`.
Then open the **Responses** tab → link it to a spreadsheet named *“Aventus
International School, Kot Sultan — Alumni Data”* so it matches this one.

---

## Ideas for later

- **Email or WhatsApp column**: add one more entry to the `QUESTIONS` array in
  `Code.gs` (copy an existing block, change `en`, `ur`, both help texts), then run
  `resetSetup()` and `createAlumniForm()`.
- **Full Urdu form**: change `bilingualTitle()` to return only `q.ur` if you ever want
  a purely Urdu version for older alumni.
- **Sorted view**: in the spreadsheet use *Data → Create a filter view*, so the tidy
  list stays separate from the raw responses.
