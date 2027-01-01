# Creates .env for a first run on Windows, with fresh random secrets.
$path = Join-Path (Get-Location) ".env"
$text = [IO.File]::ReadAllText((Join-Path (Get-Location) ".env.example"))
function Set-Value($name, $value) {
    $script:text = [regex]::Replace($script:text, "(?m)^$name=[^\r\n]*", "$name=$value")
}
foreach ($name in "BETTER_AUTH_SECRET", "BACKEND_AUTH_SECRET", "APP_SETTINGS_ENCRYPTION_KEY") {
    $bytes = New-Object byte[] 32
    [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
    Set-Value $name ([BitConverter]::ToString($bytes).Replace("-", "").ToLower())
}
Set-Value "LLM" "google-gla:gemini-3-flash-preview"
[IO.File]::WriteAllText($path, $text)
