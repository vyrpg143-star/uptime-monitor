# Pipeline

The pipeline is defined in [ci.yml](../.github/workflows/ci.yml) and has three jobs. `docker` starts
only if `test` and `terraform` pass.

## Job 1: test

| Step | Purpose |
|---|---|
| `ruff check .` | Finds mistakes and style problems without running the code |
| `pytest` | Tests the app with a temporary database and no real network requests |

## Job 2: terraform

| Step | Purpose |
|---|---|
| `terraform fmt -check` | Fails if the files are not formatted |
| `terraform validate` | Finds mistakes in the [AWS files](../deploy/) |
| `terraform test` | Checks rules such as "the database is private", with a pretend AWS account |

This job never signs in to AWS and creates nothing.

## Job 3: docker

| Step | Purpose |
|---|---|
| Start the app and MySQL | Builds the image and waits until the containers are healthy, using a random password made for that run |
| Check a website from start to finish | Adds `https://example.com` and waits until the dashboard's API says it is up |
| Data survives a restart | Removes the containers, starts them again and confirms the website is still listed |
| Scan the image | Stops the pipeline if there is a critical vulnerability that already has a fix |
| Publish the image | Pushes to GitHub Container Registry, on pushes to `main` only |

The unit tests use SQLite, so this job is what proves the app works with MySQL.

## Image tags

| Tag | Use |
|---|---|
| Commit ID | Never reused, so it shows exactly which code is running and can be used to go back |
| `latest` | The newest successful build |

The image that is published is the same one that was tested and scanned. It is not built again.

## Security

- The pipeline can only read the code by default. Only the `docker` job can also publish images.
- It signs in with the temporary token GitHub creates for each run, so no password is stored.
- Outside actions are pinned to an exact commit, so they cannot change without a visible edit.

## If it fails

1. Open the **Actions** tab, then the red run, then the red step.
2. If a container failed, read **Show logs if something failed**.
3. If the registry answers `denied` once, choose **Re-run failed jobs**. This happened on the first
   publish and passed on a retry.
