Set WshShell = CreateObject("WScript.Shell")
userProfile = WshShell.ExpandEnvironmentStrings("%USERPROFILE%")
pythonPath = userProfile & "\AppData\Local\Python\bin\pythonw.exe"
WshShell.CurrentDirectory = "E:\product\trade"
WshShell.Run """" & pythonPath & """ trading_desk.py", 0, False
