/**
 * ============================================================================
 *  AVENTUS INTERNATIONAL SCHOOL, KOT SULTAN  (formerly Allied School, Kot Sultan)
 *  Alumni Data Collection — Google Form generator  (English + Urdu)
 * ============================================================================
 *
 *  WHAT THIS DOES
 *  1. Creates the alumni Google Form with all six questions written in BOTH
 *     English and Urdu, required fields set and the mobile number checked.
 *  2. Links the form to the spreadsheet below, so every response is saved
 *     automatically on a tab called "Form Responses 1".
 *  3. Freezes the response tab header row and widens its columns.
 *  4. Makes the form openable by anyone with the link (so alumni can fill it).
 *  5. Writes the live link + edit link into the "Read Me" tab and the log.
 *
 *  USAGE
 *  • New form          → run  createAlumniForm()
 *  • Form already made  → run  addUrduToExistingForm()   (keeps the same link
 *                         and all existing responses; only adds Urdu text)
 *  • Start from scratch → run  resetSetup()  then  createAlumniForm()
 *
 *  HOW TO SET UP  (one time, about 2 minutes)
 *  1. Open  https://script.google.com/home/projects/create
 *  2. Replace the sample code with this whole file, then press Save.
 *  3. In the function dropdown pick the function you want and press Run.
 *  4. Approve the permissions Google asks for (it is your own script).
 *  5. Read the result in  View > Execution log .
 * ============================================================================
 */

/** The spreadsheet that receives the responses. */
var SPREADSHEET_ID = '1dJql4UyKpzklKzaS-v7bX26JqaVh6fNMV6_nu-PgeNM';

var FORM_TITLE =
  'Aventus International School, Kot Sultan — Alumni Data | سابق طلباء کا ڈیٹا';

var FORM_DESCRIPTION =
  'Assalam-o-Alaikum!\n\n' +
  'We are compiling a directory of our former students. Whether you studied here as ' +
  'Allied School, Kot Sultan or as Aventus International School, Kot Sultan — you are ' +
  'part of our family and we would love to hear from you.\n\n' +
  'The details you share will be used only to stay in touch with you, to share school ' +
  'news and to invite you to alumni events. It takes less than two minutes.\n\n' +
  'Thank you for staying connected.\n\n' +
  '— — —\n\n' +
  'السلام علیکم!\n\n' +
  'ہم اپنے سابق طلباء کی ایک فہرست تیار کر رہے ہیں۔ آپ نے یہاں ایلائیڈ اسکول، کوٹ سلطان ' +
  'کے طور پر تعلیم حاصل کی ہو یا ایوینٹس انٹرنیشنل اسکول، کوٹ سلطان کے طور پر — آپ ہمارے ' +
  'خاندان کا حصہ ہیں اور ہم آپ سے رابطہ رکھنا چاہتے ہیں۔\n\n' +
  'آپ کی دی گئی معلومات صرف آپ سے رابطے، اسکول کی خبریں شیئر کرنے اور سابق طلباء کی ' +
  'تقریبات میں مدعو کرنے کے لیے استعمال ہوں گی۔ یہ فارم بھرنے میں دو منٹ سے بھی کم وقت لگے گا۔\n\n' +
  'رابطے میں رہنے کا شکریہ۔';

var THANK_YOU_MESSAGE =
  'Thank you! Your details have been saved and the school will stay in touch with you. ' +
  'Please share this form with other alumni of the school.\n\n' +
  'شکریہ! آپ کی معلومات محفوظ کر لی گئی ہیں، اسکول آپ سے رابطے میں رہے گا۔ ' +
  'براہ کرم یہ فارم اسکول کے دیگر سابق طلباء کے ساتھ بھی شیئر کریں۔';

/** Mobile numbers: 0300-1234567, 03001234567, +923001234567, 00923001234567, 923001234567 */
var PHONE_PATTERN = '^(\\+92|0092|92|0)?3[0-9]{2}[- ]?[0-9]{7}$';

var PHONE_VALIDATION_MESSAGE =
  'Please write a valid mobile number, for example 0300-1234567 or +923001234567.\n' +
  'براہ کرم درست موبائل نمبر لکھیں، مثلاً 0300-1234567 یا +923001234567۔';

/**
 * Every question, in order. `en` and `ur` are joined into one bilingual title,
 * so each question on the form shows both languages.
 */
var QUESTIONS = [
  {
    type: 'text',
    en: 'Student name',
    ur: 'طالب علم کا نام',
    enHelp: 'Your full name as it was written in the school register.',
    urHelp: 'اپنا پورا نام لکھیں جیسا اسکول کے رجسٹر میں درج تھا۔',
    required: true
  },
  {
    type: 'text',
    en: 'In which year were you a student here?',
    ur: 'آپ یہاں کس سال کے طالب علم تھے؟',
    enHelp: 'Write your final year, for example 2016 — or a range such as 2013–2017.',
    urHelp: 'اپنا آخری سال لکھیں، مثلاً 2016 — یا 2013 سے 2017 تک۔',
    required: true
  },
  {
    type: 'text',
    en: 'What are you doing now?',
    ur: 'اب آپ کیا کر رہے ہیں؟',
    enHelp: 'For example: studying BS Computer Science, working at XYZ company, running my own business.',
    urHelp: 'مثلاً: بی ایس کمپیوٹر سائنس پڑھ رہا/رہی ہوں، کسی کمپنی میں نوکری، یا اپنا کاروبار۔',
    required: true
  },
  {
    type: 'text',
    en: 'Current institute, university or organisation',
    ur: 'موجودہ ادارہ، یونیورسٹی یا کمپنی',
    enHelp: 'The school, college, university or company you are with today. Write N/A if none.',
    urHelp: 'آج آپ جس اسکول، کالج، یونیورسٹی یا کمپنی سے وابستہ ہیں۔ اگر کوئی نہیں تو N/A لکھیں۔',
    required: false
  },
  {
    type: 'paragraph',
    en: 'Any achievement you are proud of?',
    ur: 'کوئی ایسی کامیابی جس پر آپ کو فخر ہے؟',
    enHelp: 'A degree, a job, a business, a competition, a social contribution — anything you would like the school to know about.',
    urHelp: 'کوئی ڈگری، نوکری، کاروبار، مقابلہ یا سماجی خدمت — کوئی بھی ایسی بات جو آپ اسکول کو بتانا چاہیں۔',
    required: false
  },
  {
    type: 'phone',
    en: 'Mobile number',
    ur: 'موبائل نمبر',
    enHelp: 'Pakistani mobile number, for example 0300-1234567.',
    urHelp: 'پاکستانی موبائل نمبر، مثلاً 0300-1234567۔',
    required: true
  }
];

/**
 * Column widths for the response sheet, in order:
 * Timestamp, name, year, doing now, institute, achievement, mobile.
 */
var SHEET_WIDTHS = [150, 180, 200, 230, 230, 300, 140];

// ---------------------------------------------------------------------------
//  MAIN ENTRY POINTS
// ---------------------------------------------------------------------------

/**
 * Creates the alumni form (English + Urdu), links it to the spreadsheet
 * and formats it. Does nothing new if a form was already created — in that
 * case it just prints the existing links.
 */
function createAlumniForm() {
  var props = PropertiesService.getScriptProperties();
  var existingId = props.getProperty('FORM_ID');

  if (existingId) {
    var existing = FormApp.openById(existingId);
    Logger.log('A form was already created by this script — nothing new was made.\n' +
               'Live link: ' + existing.getPublishedUrl() + '\n' +
               'Edit link: ' + existing.getEditUrl() + '\n\n' +
               'To add the Urdu text to that form, run addUrduToExistingForm().\n' +
               'To build a completely fresh form, run resetSetup() first.');
    writeReadMe(existing);
    return;
  }

  var form = FormApp.create(FORM_TITLE);
  form.setDescription(FORM_DESCRIPTION);
  form.setCollectEmail(false);
  form.setAllowResponseEdits(false);
  form.setLimitOneResponsePerUser(false);
  form.setProgressBar(false);
  form.setConfirmationMessage(THANK_YOU_MESSAGE);

  buildQuestions(form);

  // ------------------------------------------------- responses into the sheet
  form.setDestination(FormApp.DestinationType.SPREADSHEET, SPREADSHEET_ID);

  // ------------------------------------------- let anyone with the link answer
  try {
    DriveApp.getFileById(form.getId())
            .setSharing(DriveApp.Access.ANYONE_WITH_LINK, DriveApp.Permissions.VIEW);
  } catch (err) {
    Logger.log('WARNING: could not open the form to "anyone with the link" — ' +
               'open the edit link and share it manually.\n' + err);
  }

  var responseTab = styleResponseTab();

  props.setProperty('FORM_ID', form.getId());

  writeReadMe(form, responseTab);

  Logger.log('Alumni form created successfully.\n\n' +
             'LIVE LINK (share this with alumni):\n' + form.getPublishedUrl() + '\n\n' +
             'EDIT LINK (yours only):\n' + form.getEditUrl() + '\n\n' +
             'Responses are saved in:\n' +
             SpreadsheetApp.openById(SPREADSHEET_ID).getUrl() +
             (responseTab ? '  →  tab "' + responseTab + '"' : ''));
}

/**
 * Adds the Urdu translation to a form this script already created, WITHOUT
 * changing its link and WITHOUT touching any responses already collected.
 * Safe to run more than once.
 */
function addUrduToExistingForm() {
  var props = PropertiesService.getScriptProperties();
  var formId = props.getProperty('FORM_ID');

  if (!formId) {
    Logger.log('No form created by this script was found.\n' +
               'Run createAlumniForm() to build the bilingual form.');
    return;
  }

  var form = FormApp.openById(formId);

  form.setTitle(FORM_TITLE);
  form.setDescription(FORM_DESCRIPTION);
  form.setConfirmationMessage(THANK_YOU_MESSAGE);

  var updated = applyTranslations(form);
  writeReadMe(form);

  Logger.log('Urdu translation added to ' + updated + ' question(s).\n\n' +
             'LIVE LINK (unchanged, keep sharing this):\n' + form.getPublishedUrl());
}

/**
 * Forgets the previously created form so createAlumniForm() can build a new one.
 * This does NOT delete the old form — remove it from Drive yourself if unwanted.
 */
function resetSetup() {
  PropertiesService.getScriptProperties().deleteProperty('FORM_ID');
  Logger.log('Memory cleared. Run createAlumniForm() to build a fresh bilingual form.');
}

// ---------------------------------------------------------------------------
//  BUILDING AND TRANSLATING
// ---------------------------------------------------------------------------

/** Creates every question on a brand-new form. */
function buildQuestions(form) {
  for (var i = 0; i < QUESTIONS.length; i++) {
    var q = QUESTIONS[i];

    if (q.type === 'paragraph') {
      var para = form.addParagraphTextItem()
          .setTitle(bilingualTitle(q))
          .setHelpText(bilingualHelp(q));
      // setRequired must come last, otherwise Google drops it.
      para.setRequired(q.required);

    } else if (q.type === 'phone') {
      var validation = FormApp.createTextValidation()
          .setHelpText(PHONE_VALIDATION_MESSAGE)
          .requireTextMatchesPattern(PHONE_PATTERN)
          .build();

      var phone = form.addTextItem()
          .setTitle(bilingualTitle(q))
          .setHelpText(bilingualHelp(q));

      phone.setValidation(validation);
      phone.setRequired(q.required);

    } else {
      var text = form.addTextItem()
          .setTitle(bilingualTitle(q))
          .setHelpText(bilingualHelp(q));
      text.setRequired(q.required);
    }
  }
}

/**
 * Applies the English + Urdu text to the items of an existing form, matching
 * each question by the English part of its title. Returns how many were changed.
 */
function applyTranslations(form) {
  var items = form.getItems();
  var changed = 0;

  for (var q = 0; q < QUESTIONS.length; q++) {
    var question = QUESTIONS[q];

    for (var i = 0; i < items.length; i++) {
      var item = items[i];
      var title = item.getTitle();

      // Match on the English title, so it also works on a form whose
      // questions were written by hand before this script existed.
      if (title.indexOf(question.en) === 0) {
        item.setTitle(bilingualTitle(question));
        item.setHelpText(bilingualHelp(question));
        changed++;
        break;
      }
    }
  }
  return changed;
}

function bilingualTitle(q) {
  return q.en + ' / ' + q.ur;
}

function bilingualHelp(q) {
  return q.enHelp + '\n\n' + q.urHelp;
}

// ---------------------------------------------------------------------------
//  SPREADSHEET HELPERS
// ---------------------------------------------------------------------------

/**
 * Freezes the response tab and widens its columns so the answers are readable.
 *
 * Row 1 is deliberately left untouched: Google now stores form responses in a
 * typed table, and writing into those header cells makes Sheets reject the
 * whole request. The headers therefore stay exactly as the questions are named.
 *
 * Returns the name of the response tab, or '' if it cannot be found.
 */
function styleResponseTab() {
  var ss = SpreadsheetApp.openById(SPREADSHEET_ID);
  var sheets = ss.getSheets();
  var target = null;

  for (var i = 0; i < sheets.length; i++) {
    if (sheets[i].getName().indexOf('Form Responses') === 0) {
      target = sheets[i];
      break;
    }
  }
  if (!target) return '';

  try { target.setFrozenRows(1); } catch (err) { /* already frozen — fine */ }

  for (var c = 0; c < SHEET_WIDTHS.length; c++) {
    try { target.setColumnWidth(c + 1, SHEET_WIDTHS[c]); } catch (err) { /* ignore */ }
  }

  return target.getName();
}

/**
 * Rewrites the "Read Me" tab with the finished links.
 */
function writeReadMe(form, responseTabName) {
  var ss = SpreadsheetApp.openById(SPREADSHEET_ID);
  var sheet = ss.getSheetByName('Read Me') || ss.insertSheet('Read Me', 0);

  sheet.getRange(1, 1, 60, 3).clearContent();

  var head = [
    'AVENTUS INTERNATIONAL SCHOOL, KOT SULTAN   (formerly Allied School, Kot Sultan)',
    'Alumni Data Collection — Google Form + Google Sheet   |   سابق طلباء کا ڈیٹا'
  ];
  sheet.getRange(1, 1, head.length, 1).setValues(head.map(function (r) { return [r]; }));

  sheet.getRange(4, 1).setValue('Live form link — share this with your alumni:');
  sheet.getRange(4, 2).setFormula('=HYPERLINK("' + form.getPublishedUrl() + '","Open the alumni form")');
  sheet.getRange(5, 1).setValue('Form edit link — for the school only:');
  sheet.getRange(5, 2).setFormula('=HYPERLINK("' + form.getEditUrl() + '","Edit the form")');
  sheet.getRange(6, 1).setValue('Form ID');
  sheet.getRange(6, 2).setValue(form.getId());

  var notes = [
    [''],
    ['RESPONSES'],
    ['Every submission is saved automatically on the tab:  ' +
      (responseTabName ? responseTabName : 'Form Responses 1')],
    ['This spreadsheet:  ' + ss.getUrl()],
    ['The form shows every question in English and Urdu. The sheet keeps the questions as column headings.'],
    [''],
    ['TO SHARE THE FORM'],
    ['Send the live link above on WhatsApp, Facebook or the school page — anyone can open it.'],
    ['To put a QR code on a poster, paste the live link into a free QR generator.'],
    [''],
    ['IF THE FORM EVER NEEDS THE URDU TEXT AGAIN'],
    ['Run  addUrduToExistingForm  in the script — it keeps the same link and all responses.']
  ];
  sheet.getRange(8, 1, notes.length, 1).setValues(notes);

  sheet.getRange(1, 1).setFontWeight('bold').setFontSize(14).setFontColor('#0f5950');
  sheet.getRange(2, 1).setFontWeight('bold');
  sheet.getRange(4, 1).setFontWeight('bold');
  sheet.getRange(5, 1).setFontWeight('bold');
  sheet.getRange(9, 1).setFontWeight('bold');
  sheet.getRange(1, 1, 22, 2).setVerticalAlignment('top').setWrap(true);
  sheet.setColumnWidth(1, 520);
  sheet.setColumnWidth(2, 220);
}
