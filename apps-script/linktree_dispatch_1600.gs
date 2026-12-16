/**
 * Optional Google Apps Script exact-minute dispatcher for linktree-autopilot
 * at 16:00 PKT (Asia/Karachi) daily.
 *
 * Note: .github/workflows/daily.yml already includes native daily GitHub
 * schedules (16:03 / 16:23 / 16:47 PKT) AND a same-day duplicate guard, so
 * this Apps Script trigger is optional — only needed if you want exact
 * 16:00:00 PKT precision without GitHub's cron queue delay.
 */

var LINKTREE_OWNER = 'PriNce1324';
var LINKTREE_REPO = 'Prince';                 // this repository
var LINKTREE_WORKFLOW = 'daily.yml';
var LINKTREE_BRANCH = 'master';               // default branch of the repo
var LINKTREE_TZ = 'Asia/Karachi';
var LINKTREE_TOKEN_PROPERTY = 'GITHUB_TOKEN';
var LINKTREE_ALERT_EMAIL_PROPERTY = 'ALERT_EMAIL';

function linktreeAlertAddress_() {
  var props = PropertiesService.getScriptProperties();
  return props.getProperty(LINKTREE_ALERT_EMAIL_PROPERTY) ||
         Session.getEffectiveUser().getEmail() ||
         Session.getActiveUser().getEmail();
}

function sendLinktreeFailureEmail_(detail) {
  var recipient = linktreeAlertAddress_();
  if (!recipient) {
    Logger.log('No alert recipient configured: ' + detail);
    return;
  }
  MailApp.sendEmail(
    recipient,
    '[linktree-autopilot] dispatch failed at 16:00 PKT',
    'Apps Script could not dispatch the daily Linktree Autopilot workflow.\n\n' +
    'Repository: ' + LINKTREE_OWNER + '/' + LINKTREE_REPO + '\n' +
    'Workflow: ' + LINKTREE_WORKFLOW + '\n' +
    'Time (PKT): ' + Utilities.formatDate(new Date(), LINKTREE_TZ, 'yyyy-MM-dd HH:mm:ss') + '\n\n' +
    'Details: ' + String(detail).slice(0, 1500)
  );
}

function dailyLinktreeAutopilot() {
  var token = PropertiesService.getScriptProperties().getProperty(LINKTREE_TOKEN_PROPERTY);
  if (!token) {
    var missing = 'Script Property GITHUB_TOKEN is missing.';
    sendLinktreeFailureEmail_(missing);
    throw new Error(missing);
  }

  var url = 'https://api.github.com/repos/' + LINKTREE_OWNER + '/' + LINKTREE_REPO +
            '/actions/workflows/' + LINKTREE_WORKFLOW + '/dispatches';
  var failureEmailSent = false;
  try {
    var response = UrlFetchApp.fetch(url, {
      method: 'post',
      contentType: 'application/json',
      headers: {
        Authorization: 'Bearer ' + token,
        Accept: 'application/vnd.github+json',
        'X-GitHub-Api-Version': '2022-11-28'
      },
      payload: JSON.stringify({
        ref: LINKTREE_BRANCH,
        inputs: { mode: 'auto', only: 'all' }
      }),
      muteHttpExceptions: true
    });
    var code = response.getResponseCode();
    if (code !== 204) {
      var detail = 'GitHub API returned HTTP ' + code + ': ' +
                   (response.getContentText() || '(empty response body)').slice(0, 1500);
      failureEmailSent = true;
      sendLinktreeFailureEmail_(detail);
      throw new Error(detail);
    }
    Logger.log('linktree-autopilot dispatch accepted (HTTP 204).');
  } catch (err) {
    if (!failureEmailSent) sendLinktreeFailureEmail_(String(err));
    throw err;
  }
}

/** Install a daily 16:00 PKT trigger without touching existing triggers. */
function installLinktree1600Trigger() {
  var token = PropertiesService.getScriptProperties().getProperty(LINKTREE_TOKEN_PROPERTY);
  if (!token) throw new Error('Set Script Property GITHUB_TOKEN before installing triggers.');

  ScriptApp.getProjectTriggers().forEach(function(trigger) {
    if (trigger.getHandlerFunction() === 'dailyLinktreeAutopilot') {
      ScriptApp.deleteTrigger(trigger);
    }
  });

  ScriptApp.newTrigger('dailyLinktreeAutopilot')
    .timeBased()
    .atHour(16)
    .nearMinute(0)
    .inTimezone(LINKTREE_TZ)
    .everyDays(1)
    .create();
  Logger.log('Installed dailyLinktreeAutopilot trigger near 16:00 PKT.');
}
