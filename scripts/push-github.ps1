param(
    [Parameter(Mandatory = $true)]
    [string]$RepositoryUrl,

    [string]$Branch = "test"
)

$ErrorActionPreference = "Stop"

if (Test-Path ".git") {
    throw "当前目录已经包含 .git，请确认目录后再执行。"
}

$BlockedFiles = @(
    ".env",
    "data/answers.json",
    "data/employees.json",
    "data/draw_records.json",
    "data/quiz.db"
)

foreach ($File in $BlockedFiles) {
    if (Test-Path $File) {
        throw "检测到不应进入 GitHub 的文件：$File"
    }
}

git init
git checkout -b $Branch
git add .
git commit -m "feat: update campaign visual and lottery rules v0.4.0"
git remote add origin $RepositoryUrl
git push -u origin $Branch

Write-Host "已推送到分支：$Branch"
