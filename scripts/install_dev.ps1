# Install qsr_ics in editable mode with dev deps.
# Forces the pip build to use the same Rust toolchain as this shell (avoids
# "rustc 1.61" when your default is newer, e.g. 1.71+).
# Run from repo root with .venv activated: .\scripts\install_dev.ps1

$ErrorActionPreference = "Stop"

$rustcPath = Get-Command rustc -ErrorAction SilentlyContinue
$cargoPath = Get-Command cargo -ErrorAction SilentlyContinue

if (-not $rustcPath) {
    Write-Error "rustc not found on PATH. Install Rust (rustup.rs) and ensure this shell has it on PATH."
}
if (-not $cargoPath) {
    Write-Error "cargo not found on PATH. Install Rust (rustup.rs) and ensure this shell has it on PATH."
}

$env:RUSTC = $rustcPath.Source
$env:CARGO = $cargoPath.Source
Write-Host "Using RUSTC=$env:RUSTC"
Write-Host "Using CARGO=$env:CARGO"
& rustc --version

pip install -e ".[dev]"
