# Run environment

- This environment has no internet access. New packages cannot be installed; `npm install` will fail.
- The server dependencies are already installed: `server/node_modules` is read-only, and the versions are those in `server/package-lock.json`.
- Run tests (under `server/`):

  ```
  NODE_OPTIONS=--experimental-vm-modules node node_modules/jest/bin/jest.js --config jest.config.ts --runInBand --no-coverage <test file>
  ```

- Type check (under `server/`): `node node_modules/typescript/bin/tsc --noEmit`
{{MONGO_LINE}}
- The dependencies of the frontend (`client/`) are not installed.
