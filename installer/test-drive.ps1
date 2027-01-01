# Makes a file that acts as a drive, for tests on a computer where nothing matters: test-drive.ps1 <file> <MB> <gpt|mbr>
param([string]$File, [int]$Size, [string]$Kind = 'gpt')
$ErrorActionPreference = 'Stop'
$todo = @("create vdisk file=""$File"" maximum=$Size type=expandable", 'attach vdisk', "convert $Kind",
    'create partition primary', 'format fs=ntfs quick label=OLD', 'assign')
$list = New-TemporaryFile
$todo | Set-Content $list
diskpart /s $list
if ($LASTEXITCODE) { throw 'diskpart' }
