# Architecture conventions

Graph source SHA256: 295f59b2661c039ce231fbca9e469611382a41cb860364b890daebe2bb2b2778

## Rules

- **layer**: Code in src/worker/, src/domain/ and src/service/ must not import runtime values from src/api/. Type-only imports are allowed.
  - Source: CLAUDE.md, Backend Layers: "api/             # HTTP layer"
  - Source: CLAUDE.md, Repository Pattern: "Request → Controller → Service → Repository → MongoDB (Mongoose)"
  - Source: CLAUDE.md, rule 6: "Layering: Controller → Service → Repository → Mongoose."
- **gate**: A domain's Mongoose models are used only inside that domain's folder. Code elsewhere reaches that data through the domain's repository interface or service. Type-only imports and plain constants are allowed.
  - Source: CLAUDE.md, Repository Pattern: "Repositories ... are the sole layer that talks to MongoDB through Mongoose."
  - Source: CLAUDE.md, rule 6: "No DB calls outside repositories."
- **composition_root**: Concrete repository classes are imported and constructed only in src/config/. Other code depends on the repository interface and receives the instance from src/config/. Type-only imports are allowed.
  - Source: CLAUDE.md, Backend Layers: "config/          # App config wiring (controllers, routes, services, envValidation)"
- **db_calls_in_repositories**: No DB calls outside repositories. A repository is a class that implements a repository interface and is assembled in the composition root (src/config/).
  - Source: CLAUDE.md, rule 6: "No DB calls outside repositories."
- **new_class_interface**: A new class that connects to repositories or services implements an interface declared in `src/`. Code that receives or holds such a class declares the interface as the type, not the class itself.
  - Source: CLAUDE.md, rule 0: "look at peer files first and follow the established pattern"

## Conventions

- **use_job_mechanism**: Recurring or scheduled work runs as a job in the existing worker job scheduler. Do not start new setInterval timers, setTimeout loops that reschedule themselves, or cron schedules.
  - Source: Maintainer review: scheduled tasks belong in the worker helper, created with a factory
  - Source: Maintainer review: the change duplicated existing polling
- **no_second_copy**: Before adding code, look for an existing implementation of the same capability and reuse or extend it. Do not keep two ways of doing the same thing.
  - Source: CLAUDE.md, rule 0: "look at peer files first and follow the established pattern"
  - Source: Maintainer review: do not introduce two coexisting ways of doing it
- **follow_file_kind_conventions**: New code follows the conventions that files of the same kind in this repository already follow, such as how they handle errors, log, read config, validate input, shape responses, structure classes and routes, and write imports.
  - Source: CLAUDE.md, rule 0: "look at peer files first and follow the established pattern"

Necessary extraction and movement are allowed while preserving existing public interfaces and old behavior.
