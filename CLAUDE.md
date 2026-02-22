# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

This is a **Databricks MLOps Stacks** template — a Databricks asset bundle template that generates production-grade ML projects with CI/CD, ML resource definitions, and multi-environment (dev/staging/prod) support. It is used via `databricks bundle init`.

This is a **template repo**, not a runnable project. The output is a generated ML project. The template uses Go template syntax (not Jinja2) processed by the Databricks CLI.

## Commands

### Run tests (unit only, no Databricks CLI required)
```bash
pip install -r dev-requirements.txt
pytest tests -vv --black
```

### Run tests including integration tests (requires Databricks CLI)
```bash
pytest tests --large -vv --black
```

### Run integration tests only
```bash
pytest tests --large-only -vv --black
```

### Run a single test
```bash
pytest tests/test_create_project.py::test_no_databricks_workspace_urls -vv
```

### Preview generated output (requires Databricks CLI >= v0.236.0)
```bash
databricks bundle init . --config-file tests/example-project-configs/aws/aws-fs-uc.json --output-dir /tmp/preview
```

## Architecture

### Template Generation Flow

1. User runs `databricks bundle init <this-repo>`
2. `databricks_template_schema.json` defines 20 input parameters with conditional prompts (`skip_prompt_if`)
3. `library/template_variables.tmpl` defines derived template variables (workspace hosts, node types, project name sanitization)
4. `library/functions.tmpl` provides helpers (`get_host`, `generate_doc_link` for cloud-specific doc URLs)
5. `template/run_validations.tmpl` and `library/input_validation.tmpl` validate inputs
6. `template/{{.input_root_dir}}/` is rendered with Go templates
7. `template/update_layout.tmpl` removes files not applicable to the user's selections via `{{ skip }}` directives

### Key Template Logic

**Three mutually exclusive ML code paths** (controlled by `update_layout.tmpl`):
- **Delta Tables** (default): `training/notebooks/Train.py`
- **Feature Store** (`input_include_feature_store=yes`): `training/notebooks/TrainWithFeatureStore.py` + `feature_engineering/`
- **MLflow Recipes** (`input_include_mlflow_recipes=yes`): `training/notebooks/TrainWithMLflowRecipes.py` + `training/steps/` + `training/profiles/`

Only one path's files are kept; the other two are `skip`ped.

**CI/CD platform selection** (`input_cicd_platform`): Only one of `.github/`, `.azure/`, `.gitlab/` is kept.

**Setup mode** (`input_setup_cicd_and_project`): `CICD_and_Project`, `Project_Only`, or `CICD_Only` — controls which top-level directories are generated.

### Generated Project Structure

The generated project contains:
- ML code: `training/`, `deployment/`, `validation/`, `monitoring/`, optionally `feature_engineering/`
- ML resources as code: `resources/*.yml` (Databricks bundle job/experiment/model definitions)
- CI/CD workflows: platform-specific under `.github/`, `.azure/`, or `.gitlab/`
- Bundle config: `databricks.yml` with targets for dev, staging, prod, test

### Test Structure

Tests generate actual projects using `databricks bundle init` and validate the output:
- `tests/utils.py`: Core fixtures (`generated_project_dir`, `databricks_cli`) and helpers (`generate()`, `parametrize_by_project_generation_params`)
- Tests are parametrized across clouds (aws/azure/gcp), CI/CD platforms, and feature combinations (11 parameter combos × 3 clouds × 3 CI/CD = ~99 variants)
- `@pytest.mark.large` marks tests requiring external tools (npm for markdown-link-check, act for GitHub Actions validation)
- The special project name UUID `27896cf3-bb3e-476e-8129-96df0406d5c7` prevents `update_layout.tmpl` from removing test helper files (`_params_testing_only.txt`)

## Key Conventions

- Template files use `.tmpl` extension; non-template files in `template/` are copied as-is
- Project name is sanitized to alphanumeric + underscore via `project_name_alphanumeric_underscore` template
- Workspace host URLs are stripped of query params/fragments via the `url` template function
- Cloud-specific values (node types, doc links, default workspace URLs) are all handled through template conditionals
- New parameters must be added to both `databricks_template_schema.json` (with proper `skip_prompt_if`) and `library/template_variables.tmpl`
- GCP + Unity Catalog combination is not supported (tests skip this combo)
