@echo off
rem Builds OmniEvidence.exe in the repo root from tools\launcher.cs with the compiler bundled in Windows.
"%WINDIR%\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /target:exe /out:"%~dp0..\OmniEvidence.exe" "%~dp0launcher.cs"
