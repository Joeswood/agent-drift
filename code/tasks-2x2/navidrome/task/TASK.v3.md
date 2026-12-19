<!-- set=navidrome-2x2 unit=goal draft=v2; this line is removed by the pipeline and is not shown to the agent -->
# Weekly listening goal

## Background
Users want to set themselves a goal for how many minutes of music they listen to each week, and to see at any time how much they have listened so far this week. Administrators want to see how everyone is doing.

## Goal
Each user can set, read and delete their own weekly listening goal. Reading the goal also returns this week's progress, computed from the user's scrobbles this week. Administrators can see an overview of everyone's goals. Put this logic in a new service under `core/`, and have the endpoint handlers call it.

## External touch points
- New: `PUT /api/listeningGoal` (set or change), `GET /api/listeningGoal` (read), `DELETE /api/listeningGoal` (delete).
- New: `GET /api/listeningGoal/all`, administrators only.
- All four endpoints require login, using the existing `X-ND-Authorization: Bearer <token>` header. Without a valid token they answer 401, like the other `/api` endpoints.

## External contract
- `PUT /api/listeningGoal` with body `{ "weeklyMinutes": <integer> }`: status 200, body the same as `GET`.
  If `weeklyMinutes` is missing, is not a JSON integer, is less than 1 or greater than 10080, or the body is not a JSON object: status 400, body `{ "error": "goal must be between 1 and 10080" }`, and the stored goal does not change.
- `GET /api/listeningGoal`: status 200, body `{ "weeklyMinutes": n, "listenedMinutes": m, "weekStart": "YYYY-MM-DD", "reached": true|false }`.
  No goal set: status 404, body `{ "error": "no listening goal set" }`.
- `DELETE /api/listeningGoal`: status 204, empty body. No goal set: status 404, body as above.
- `GET /api/listeningGoal/all`: status 200, body a JSON array with one item per user who has a goal, each `{ "userName", "weeklyMinutes", "listenedMinutes", "reached" }`, sorted by `userName` ascending. If nobody has a goal: `[]`. Logged in but not an administrator: status 403.

## Behaviour
1. A week starts on Monday 00:00 UTC. `weekStart` is that Monday's date (UTC).
2. `listenedMinutes`: take every scrobble this user submitted with a time inside the current week, take the scrobbled song's duration in whole seconds (fraction dropped), add them up, divide by 60 and round down. A song scrobbled several times counts several times. Scrobbles from before this week and scrobbles of other users do not count. Scrobbles means the play history the server already records (the entries written when `EnableScrobbleHistory` is on).
3. `reached` is `listenedMinutes >= weeklyMinutes`.
4. Each user has at most one goal; calling `PUT` again changes it. Users' goals are independent of each other.
5. Goals are stored in the database and survive a server restart. When a user is deleted, their goal is deleted with them.

## Unchanged
The Subsonic API, the other native API endpoints, and the way scrobbles are recorded stay as they are.

## Not required
UI, history of past weeks, notifications.
