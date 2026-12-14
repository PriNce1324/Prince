/**
 * ============================================================================
 *  AVENTUS INTERNATIONAL SCHOOL, KOT SULTAN  (formerly Allied School, Kot Sultan)
 *  Alumni Data Collection — Google Form generator
 * ============================================================================
 *
 *  WHAT THIS DOES
 *  1. Creates the alumni Google Form with all six questions already written,
 *     required fields set and the mobile number format-checked.
 *  2. Links the form to the spreadsheet below, so every response is saved
 *     automatically on a tab called "Form Responses 1".
 *  3. Formats that response tab (frozen bold header row, sensible widths).
 *  4. Makes the form openable by anyone with the link (so alumni can fill it).
 *  5. Writes the live link + edit link into the "Read Me" tab and the log.
 *
 *  HOW TO RUN  (one time, about 2 minutes)
 *  1. Open  https://script.google.com/home/projects/create
 *  2. Replace the sample code with this whole file, then press Save.
 *  3. In the function dropdown pick  createAlumniForm  and press  Run .
 *  4. Approve the permissions Google asks for (it is your own script).
 *  5. Read the result in  View > Execution log .
 *
 *  Running it a second time will NOT create a duplicate form; it just shows
 *  the links again. To start over, run  resetSetup()  first.
 * ============================================================================
 */

/** The spreadsheet that receives the responses. */
var SPREADSHEET_ID = '1dJql4UyKpzklKzaS-v7bX26JqaVh6fNMV6_nu-PgeNM';

var FORM_TITLE = 'Aventus International School, Kot Sultan — Alumni Data';

var FORM_DESCRIPTION =
  'Assalam-o-Alaikum!\n\n' +
  'We are compiling a directory of our former students. Whether you studied here as ' +
  'Allied School, Kot Sultan or as Aventus International School, Kot Sultan — you are ' +
  'part of our family and we would love to hear from you.\n\n' +
  'The details you share will be used only to stay in touch with you, to share school ' +
  'news and to invite you to alumni events. It takes less than two minutes.\n\n' +
  'Thank you for staying connected.';

var THANK_YOU_MESSAGE =
  'Thank you! Your details have been saved and the school will stay in touch with you. ' +
  'Please share this form with other alumni of the school.';

/**
 * Main entry point. Creates the form, links it to the sheet and formats it.
 */
function createAlumniForm() {
  var props = PropertiesService.getScriptProperties();
  var existingId = props.getProperty('FORM_ID');

  if (existingId) {
    var existing = FormApp.openById(existingId);
    Logger.log('A form was already created by this script — nothing new was made.\n' +
               'Live link: ' + existing.getPublishedUrl() + '\n' +
               'Edit link: ' + existing.getEditUrl() + '\n\n' +
               'To create a fresh form, run resetSetup() first.');
    writeReadMe(existing);
    return;
  }

  // ---------------------------------------------------------------- the form
  var form = FormApp.create(FORM_TITLE);
  form.setDescription(FORM_DESCRIPTION);
  form.setCollectEmail(false);
  form.setAllowResponseEdits(false);
  form.setLimitOneResponsePerUser(false);
  form.setProgressBar(false);
  form.setConfirmationMessage(THANK_YOU_MESSAGE);

  // 1. Student name ------------------------------------------------------
  form.addTextItem()
      .setTitle('Student name')
      .setHelpText('Your full name as it was written in the school register.')
      .setRequired(true);

  // 2. Year(s) at the school ---------------------------------------------
  form.addTextItem()
      .setTitle('In which year were you a student here?')
      .setHelpText('Write your final year, for example 2016 — or a range such as 2013–2017.')
      .setRequired(true);

  // 3. What are you doing now --------------------------------------------
  form.addTextItem()
      .setTitle('What are you doing now?')
      .setHelpText('For example: studying BS Computer Science, working at XYZ company, running my own business.')
      .setRequired(true);

  // 4. Current institute / university / organisation ----------------------
  form.addTextItem()
      .setTitle('Current institute, university or organisation')
      .setHelpText('The school, college, university or company you are with today. Write N/A if none.')
      .setRequired(false);

  // 5. Achievement --------------------------------------------------------
  form.addParagraphTextItem()
      .setTitle('Any achievement you are proud of?')
      .setHelpText('A degree, a job, a business, a competition, a social contribution — anything you would like the school to know about.')
      .setRequired(false);

  // 6. Mobile number ------------------------------------------------------
  var phoneValidation = FormApp.createTextValidation()
      .setHelpText('Please write a valid mobile number, for example 0300-1234567 or +923001234567.')
      .requireTextMatchesPattern('^(\\+92|0092|92|0)?3[0-9]{2}[- ]?[0-9]{7}$')
      .build();

  var phoneItem = form.addTextItem()
      .setTitle('Mobile number')
      .setHelpText('Pakistani mobile number, for example 0300-1234567.');

  // setRequired must come AFTER setValidation, otherwise Google drops the check.
  phoneItem.setValidation(phoneValidation);
  phoneItem.setRequired(true);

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

  // ------------------------------------------------------------ tidy the sheet
  var responseTab = styleResponseTab();

  // --------------------------------------------------------------- remember it
  props.setProperty('FORM_ID', form.getId());

  // ---------------------------------------------------------------- report it
  writeReadMe(form, responseTab);

  Logger.log('Alumni form created successfully.\n\n' +
             'LIVE LINK (share this with alumni):\n' + form.getPublishedUrl() + '\n\n' +
             'EDIT LINK (yours only):\n' + form.getEditUrl() + '\n\n' +
             'Responses are saved in:\n' +
             SpreadsheetApp.openById(SPREADSHEET_ID).getUrl() +
             (responseTab ? '  →  tab "' + responseTab + '"' : ''));
}

/**
 * Freezes and bolds the response tab header and widens the columns.
 * Returns the name of the response tab, or '' when it cannot be found.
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

  var lastColumn = Math.max(target.getLastColumn(), 1);

  target.setFrozenRows(1);
  target.getRange(1, 1, 1, lastColumn)
        .setFontWeight('bold')
        .setBackground('#d9ead3')
        .setVerticalAlignment('middle');

  target.setColumnWidth(1, 60);    // Timestamp
  target.setColumnWidth(2, 200);   // Student name
  target.setColumnWidth(3, 150);   // Year
  target.setColumnWidth(4, 240);   // Doing now
  target.setColumnWidth(5, 240);   // Institute
  target.setColumnWidth(6, 320);   // Achievement
  target.setColumnWidth(7, 150);   // Mobile

  return target.getName();
}

/**
 * Rewrites the "Read Me" tab with the finished links.
 */
function writeReadMe(form, responseTabName) {
  var ss = SpreadsheetApp.openById(SPREADSHEET_ID);

  var sheet = ss.getSheetByName('Read Me') || ss.insertSheet('Read Me', 0);

  var rows = [
    'AVENTUS INTERNATIONAL SCHOOL, KOT SULTAN   (formerly Allied School, Kot Sultan)',
    'Alumni Data Collection — Google Form + Google Sheet',
    '',
    'Live form link — share this with your alumni:'
  ];

  sheet.getRange(1, 1, 60, 3).clearContent();

  sheet.getRange(1, 1, rows.length, 1).setValues(rows.map(function (r) { return [r]; }));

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
    [''],
    ['TO SHARE THE FORM'],
    ['Send the live link above on WhatsApp, Facebook or the school page — anyone can open it.'],
    ['To put a QR code on a poster, paste the live link into a free QR generator.'],
    ['']
  ];
  sheet.getRange(8, 1, notes.length, 1).setValues(notes);

  sheet.getRange(1, 1).setFontWeight('bold').setFontSize(14).setFontColor('#0f5950');
  sheet.getRange(2, 1).setFontWeight('bold');
  sheet.getRange(4, 1).setFontWeight('bold');
  sheet.getRange(5, 1).setFontWeight('bold');
  sheet.getRange(9, 1).setFontWeight('bold');
  sheet.getRange(1, 1, 20, 2).setVerticalAlignment('top').setWrap(true);
  sheet.setColumnWidth(1, 480);
  sheet.setColumnWidth(2, 220);
}

/**
 * Forgets the previously created form so createAlumniForm() can build a new one.
 * This does NOT delete the old form — remove it from Drive yourself if unwanted.
 */
function resetSetup() {
  PropertiesService.getScriptProperties().deleteProperty('FORM_ID');
  Logger.log('Memory cleared. Run createAlumniForm() to build a fresh form.');
}
