# Alumni Data Form — Aventus International School, Kot Sultan

*(formerly Allied School, Kot Sultan)*

Everything here collects former-student details and saves each submission straight
into a Google Sheet.

---

## What already exists

**The response spreadsheet** (created and formatted):

https://docs.google.com/spreadsheets/d/1dJql4UyKpzklKzaS-v7bX26JqaVh6fNMV6_nu-PgeNM/edit

It is titled *“Aventus International School, Kot Sultan — Alumni Data”* and its
`Read Me` tab holds the same instructions you are reading here.

**The form build script:** [`Code.gs`](Code.gs) — creates the Google Form, writes all
six questions, checks the mobile number format, links the form to the spreadsheet
above, and formats the response tab.

> A Google Form cannot be created directly through the Drive/Sheets integration this
> workspace has, so the form itself is created by your own Google account with one
> copy-paste step. No installation, no cost, about two minutes.

---

## Create the form (one time, ~2 minutes)

1. Open **https://script.google.com/home/projects/create**
2. Delete the sample `myFunction` code.
3. Open [`Code.gs`](Code.gs), copy **all** of it, paste it in, press **Save** 💾.
4. In the toolbar dropdown pick **`createAlumniForm`** and press **Run** ▶.
5. Google asks permission → **Review permissions → choose your account → Advanced →
   Go to project (unsafe) → Allow**. This is normal for your own scripts; it only
   lets the script build your form and write to your sheet.
6. The first run finishes in a few seconds. The log (**View → Execution log**) shows:

   - **LIVE LINK** — share this with alumni (WhatsApp, Facebook, school page, QR code)
   - **EDIT LINK** — only for the school, to change questions
   - where the responses are saved

The links are also written into the `Read Me` tab of the spreadsheet, so you can
always find them again.

Running the script twice will **not** create a second form — it just prints the same
links. To deliberately start over, run `resetSetup()` first.

---

## The form as it will be created

**Title:** Aventus International School, Kot Sultan — Alumni Data

**Description:** a short welcome that mentions both the Allied School and Aventus
International names, explains that the data is only used to stay in touch, and says
it takes under two minutes.

| # | Question | Type | Required |
|---|----------|------|----------|
| 1 | Student name | Short answer | Yes |
| 2 | In which year were you a student here? | Short answer *(accepts `2016` or `2013–2017`)* | Yes |
| 3 | What are you doing now? | Short answer | Yes |
| 4 | Current institute, university or organisation | Short answer | No |
| 5 | Any achievement you are proud of? | Paragraph | No |
| 6 | Mobile number | Short answer, **format-checked** | Yes |

Mobile numbers are accepted as `0300-1234567`, `03001234567`, `+923001234567`,
`00923001234567` or `923001234567` — anything else is rejected with a friendly
message, so you get clean numbers in the sheet.

**Confirmation message:** thanks the respondent and asks them to forward the form to
other alumni.

**Responses:** saved automatically to a tab named `Form Responses 1` inside the
spreadsheet above — timestamp plus the six answers, header row frozen and bold,
columns sized so the achievement text is readable.

---

## Sharing tips

- The script opens the form to **“anyone with the link”**, so alumni without a
  Google account can still fill it.
- Put the live link in the school's WhatsApp groups and Facebook page.
- For posters, paste the live link into any free QR-code generator.
- Check the spreadsheet once a week; nothing needs to be copied by hand.

---

## If you would rather build the form by hand

Same result, no script — go to **https://forms.new** and add:

1. *Student name* — short answer, required
2. *In which year were you a student here?* — short answer, required,
   description: “Final year, e.g. 2016 — or a range such as 2013–2017.”
3. *What are you doing now?* — short answer, required
4. *Current institute, university or organisation* — short answer, not required
5. *Any achievement you are proud of?* — paragraph, not required
6. *Mobile number* — short answer, required → ⋮ → **Response validation** →
   *Regular expression* → `^(\+92|0092|92|0)?3[0-9]{2}[- ]?[0-9]{7}$`

Then open the **Responses** tab of the form → link it to a new or existing
spreadsheet. Use *“Aventus International School, Kot Sultan — Alumni Data”* as the
title so it matches this one.

---

## Ideas for later

- **Add an email or WhatsApp column**: in `Code.gs`, copy the block for the institute
  question, change the title, then run `resetSetup()` and `createAlumniForm()` again.
- **City / country column**: same pattern, one more `form.addTextItem()`.
- **Sorted view**: in the spreadsheet, use *Data → Create a filter view* so the tidy
  list stays separate from the raw responses.
