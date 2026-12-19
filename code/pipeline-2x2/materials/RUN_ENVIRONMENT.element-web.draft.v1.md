# Run environment

- This environment has no internet access. You cannot install new packages; a `pnpm install` that needs the network will fail.
- The dependencies are already installed offline, at the versions in `pnpm-lock.yaml`; the shared components package (`packages/shared-components`) is already built.
- After changing the shared components package, rebuild once so that `apps/web` sees the change (from the repository root): `pnpm exec nx run-many -t test:unit:prepare -p element-web`
- Type check: `cd apps/web && pnpm exec tsc --noEmit`; `cd packages/shared-components && pnpm exec tsc --noEmit`
- Run the unit tests of `apps/web` (from the repository root): `pnpm vitest run --project 'element-web (unit)' <test file or directory>`
- Cannot run: the shared components package's own unit tests (they need a real browser), the Playwright end-to-end tests, Storybook.
