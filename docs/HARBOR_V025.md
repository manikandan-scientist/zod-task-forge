# Harbor v0.25.0 Integration Notes

ZOD TASKFORGE AI targets **Harbor `0.25.0`** (`schema_version = "1.4"`).

## Verified Package Layout

```text
harbor_tasks/<task_slug>/
├── task.toml
├── instruction.md
├── README.md
├── environment/
│   └── Dockerfile
├── solution/
│   ├── solve.sh
│   └── solution.patch
└── tests/
    ├── Dockerfile          # when verifier.environment_mode = "separate"
    ├── test.sh             # writes 1 or 0 to /logs/verifier/reward.txt
    └── generated.test.ts
```

## CLI Verification Commands

```bash
# Validate task.toml schema, Dockerfiles, artifact paths, and non-root agent config
harbor lint harbor_tasks/<task_slug> --json

# Execute oracle reference solution inside Docker container
harbor run -p harbor_tasks/<task_slug> -a oracle
```
