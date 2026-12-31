@echo off
echo Jarvis और लोकल Ollama को तुरंत बंद किया जा रहा है...
taskkill /F /IM ollama.exe >nul 2>&1
wmic process where "name='python.exe' and commandline like '%%D:\\AI\\jarvis\\main.py%%'" delete >nul 2>&1
echo सब कुछ सुरक्षित रूप से बंद हो गया है।
pause
