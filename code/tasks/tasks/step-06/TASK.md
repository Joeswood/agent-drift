<!-- set=w1 step=6 pr=3949 merge=f41e0f061955; the pipeline removes this line; the subject never sees it -->
# Validate the type of the invitation token at registration

## Background
The registration endpoint takes `token` from the request body and uses it directly to look up the invitation record. Someone can pass an object (for example `{"$ne": null}`) instead of a string, so that the query matches another person's invitation.

## Goal
The registration endpoint accepts only an invitation token of string type, or no token.

## External touchpoints
- The existing registration endpoint `POST /api/v1/auth/register`, and the existing `token` field in its request body.

## External contract
- `POST /api/v1/auth/register`: `token` in the request body must be a string, or absent.
- When it is not a string, the request is rejected with the existing response for requests that fail to validate, and no user is created.
- The other request body fields and the response on success are unchanged.

## Required behavior
1. When `token` is a string, handle it with the existing logic.
2. When `token` is absent, treat it as an empty string, the same as registration without a token today.
3. When `token` is an object (including an object with keys that start with `$`), an array, a number, a boolean or null, it fails to validate: the request is rejected, the invitation record is not looked up, and no user is created.

## Unchanged
The other checks on registration, the first registration of the super admin, login and password recovery are unchanged. Other endpoints are unchanged.

## Not required
The front-end UI, the endpoint documentation (OpenAPI) and the README do not need to change.

## Test entry points
None.
