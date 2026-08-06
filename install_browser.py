import subprocess
import sys
 
SELENIUMBASE_VERSION = "4.51.10"  # keep in sync with requirements.txt
 
 
def main():
    print(f"Installing seleniumbase=={SELENIUMBASE_VERSION} (separately, by design - see docstring)...")
    result = subprocess.run([
        sys.executable, "-m", "pip", "install", f"seleniumbase=={SELENIUMBASE_VERSION}",
    ])
    if result.returncode != 0:
        print("seleniumbase install failed - stopping before the Chromium step.")
        sys.exit(result.returncode)
 
    print("\nInstalling Playwright's Chromium browser (this may take a minute)...")
    result = subprocess.run([sys.executable, "-m", "playwright", "install", "chromium"])
    sys.exit(result.returncode)
 
 
if __name__ == "__main__":
    main()