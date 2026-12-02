# Dedicated browser-observer account on a shared Debian/Ubuntu VM

Keep Chromium browser work separate from the existing three repositories: dedicated unprivileged user, SSH key, home, venv, Playwright cache, runner, and log directory.

## Create account as VM administrator

```bash
sudo useradd --create-home --shell /bin/bash browserlab
sudo passwd -l browserlab
sudo chmod 700 /home/browserlab
sudo install -d -m 700 -o browserlab -g browserlab /home/browserlab/.ssh
sudo touch /home/browserlab/.ssh/authorized_keys
sudo chown browserlab:browserlab /home/browserlab/.ssh/authorized_keys
sudo chmod 600 /home/browserlab/.ssh/authorized_keys
```

Using sudoedit, append YOUR SSH public key to the authorized_keys file. Never copy a private key to the VM. Confirm SSH login. Do not add `browserlab` to sudo or docker groups.

## Install browser dependencies

Use Python 3.10+ and python3-venv provided by the system. Before installing OS packages for Playwright, review the dependency list with the admin. Do not blindly run `playwright install --with-deps` on a VM shared by multiple projects.

```bash
sudo -iu browserlab
mkdir -p ~/work ~/observations ~/actions-runner
chmod 700 ~/observations
```

Playwright downloads Chromium under the user's `~/.cache/ms-playwright`. Python dependencies live in a project-specific venv.

## Runner setup

In GitHub open `Arman17Babaei/chromium` > Settings > Actions > Runners > New self-hosted runner > Linux x64. As `browserlab`, change to `~/actions-runner` and follow GitHub's displayed download, checksum verification, and `./config.sh` commands.

Register **only for this repository**, with runner name `chromium-observer-VMNAME`, label `chromium-observer`, and work directory `_work`. Do not expose the short-lived registration token. Use a runner specific to this project, not the runner shared by the other repositories.

## Resource-limited systemd service

As administrator save the following as `/etc/systemd/system/chromium-observer-runner.service`:

```ini
[Unit]
Description=GitHub Actions Chromium observer runner
Wants=network-online.target
After=network-online.target

[Service]
User=browserlab
Group=browserlab
WorkingDirectory=/home/browserlab/actions-runner
Environment=HOME=/home/browserlab
ExecStart=/home/browserlab/actions-runner/run.sh
Restart=always
RestartSec=10
UMask=0077
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=full
CPUQuota=150%
MemoryMax=3G
TasksMax=512

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now chromium-observer-runner
sudo journalctl -u chromium-observer-runner -f
```

Adjust the cgroup caps to fit actual VM resources.

## Sparse checkout instead of cloning Chromium

```bash
sudo -iu browserlab
cd ~/work
git clone --depth 1 --filter=blob:none --sparse --branch feat/browser-observer https://github.com/Arman17Babaei/chromium.git chromium
cd chromium
git sparse-checkout set tools/browser_observer
```

Then follow `tools/browser_observer/README.md`. This repo contains the enormous Chromium source tree; a normal clone is unnecessary.

## Security caution

The repository is **public**, and a self-hosted runner executes repository workflow code with VM-user privileges. Do not allow untrusted pull request code to run there. This workflow is manual-only; restrict repository collaborators and secrets. Unix users and systemd resource caps are useful isolation but are not a full sandbox. For adversarial testing a disposable VM is safer.

The manual workflow stores redacted observation metadata in `/home/browserlab/observations` (mode 700) instead of publishing a GitHub artifact. GitHub only surfaces manual workflow dispatch after the workflow exists on the default branch.
