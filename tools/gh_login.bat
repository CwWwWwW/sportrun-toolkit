@echo off
set HTTP_PROXY=http://127.0.0.1:7897
set HTTPS_PROXY=http://127.0.0.1:7897
set GH_CONFIG_DIR=C:\Users\PC\Documents\deepseek-harness\default-workspace\sportrun\tools\gh-config
echo. | "C:\Users\PC\Documents\deepseek-harness\default-workspace\sportrun\tools\gh\gh.exe" auth login --hostname github.com --git-protocol https --web --skip-ssh-key
