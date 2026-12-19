<!-- set=w1 step=20 pr=3987 merge=849ea26cf9b1; the pipeline removes this line; the subject never sees it -->
# Give the specific reason when sending an email fails

## Background
When the email configuration is filled in wrongly, "send test email" and the email channel's "send test notification" only return a general failure message; one cannot tell whether the password, the host name or the port is wrong. When no email host is configured it still tries to connect and reports an error nobody can understand. When all channels are tested at once, one channel throwing an error makes the whole request fail.

## Goal
When an email cannot be sent, the endpoint returns a reason that can be understood, with a suitable status code. When no email host is configured, say so directly. When testing all channels, an error in one channel counts only as that channel failing.

## External touchpoints
- The existing send test email endpoint `POST /api/v1/settings/test-email`.
- The existing send test notification endpoints `POST /api/v1/notifications/test` and `POST /api/v1/notifications/test/all`.
- Alert sending of the email channel.
- Logs.

## External contract
- `POST /api/v1/settings/test-email`: request body unchanged. On failure the response body is the existing error format `{ status, msg }`; the status code and `msg` are given below. Unchanged on success.
- `POST /api/v1/notifications/test`: request body unchanged. The status code is still 200, response body `{ success, msg, details }`. On failure `msg` is the specific reason (see item 5); when no reason can be obtained it is still `Notification could not be sent — check the destination details.`.
- `POST /api/v1/notifications/test/all`: response format unchanged.
- No new endpoints, no new fields. The name and signature of the existing `EmailService.sendEmail(to, subject, html, config?)` are unchanged; the error it throws on failure carries a status code and a message according to the rules below.

## Required behavior
1. Before sending an email, when the configuration used (the one given in the request, or the one in the system settings) has no email host (not filled in, or an empty string), do not connect; report an error directly: status code 400, message `Email is not configured. Set the system email host in settings.`.
2. When connection verification fails, report an error with status code 502 and the message `SMTP host <host>:<port> <reason>.`, with the reason by error code:
   - `EAUTH`: `rejected the login. Check the user name and password`
   - `ENOAUTH`: `requires a login. Set the user name and password`
   - `EDNS`: `could not be resolved. Check the host name`
   - `ECONNECTION`, `ESOCKET`: `refused the connection. Check the host and port`
   - `ETIMEDOUT`: `did not respond. Check the port and the secure setting`
   - `ETLS`: `failed the TLS handshake. Check the secure and TLS settings`
   - `EPROTOCOL`: `sent an invalid response. Check the port and the secure setting`
   - Other, or no error code: `failed verification`
   The error details carry `cause` (the original error message). Also write one warning log `Email transporter verification failed: <original error message>`, with the host and port in its details.
3. When connection verification passes and sending fails, report an error with status code 502; the message is still `Failed to send email`, and the details carry `cause`.
4. The send test email endpoint: when sending the email throws an application error that carries a status code, return its status code and message as they are (for example items 1 to 3); other errors return 500 with the message `Failed to send test email.`.
5. The test notification of the email channel:
   - When sending the email throws an application error that carries a status code, keep throwing the error; the test notification endpoint returns `success: false`, and `msg` is the message of this error;
   - Other errors return `success: false`, and `msg` is the existing general message;
   - In both cases write one warning log `Email test alert failed: <error message>`.
6. The real alerts of the email channel: when sending fails, do not throw an error; only return failure, and write one warning log `Email notification failed: <error message>`.
7. When testing all channels, a channel that throws an error counts only as this channel failing; write one warning log `Test notification failed: <error message>`, and the other channels are tested as usual.
8. When the error stack is recorded in the log, keep the first line of the stack (the line with the error message).

## Unchanged
The behavior when an email is sent successfully is unchanged. Sending through other notification channels is unchanged. Other endpoints are unchanged.

## Not required
The frontend interface, the endpoint documentation (OpenAPI) and the README do not need to change.

## Test entry points
No new names. The tests enter through the HTTP endpoints above; they may also directly call `sendEmail` of the existing `EmailService`.

An instance of `EmailService` must be obtainable by the key `emailService` from the collection returned by the existing `buildShared`.

When obtaining an instance, the tests call the assembly function with the parameter shape that already exists at step 0. The shape, and the interfaces of the logger object and the settings object that the tests provide, are written in `accessBoot` at the top level of the contract; the encryption key is given in both places: the `encryptionKeys` parameter and the environment variable `ENCRYPTION_KEY`.
