' ==============================================================================
' Travel_Finder — Headless VBScript Launcher
' ==============================================================================
' # ARCHITETTURA: Wrapper VBScript per avvio silenzioso con feedback transitorio (Popup auto-closing a 3s).
'   Risolve la sensazione di "blocco/mancato avvio" fornendo un segnale visivo immediato all'utente
'   mentre il processo batch gestisce in background Docker e l'apertura del browser.
' # TRADE-OFF: Esecuzione asincrona (bWaitOnReturn=False) via %comspec% con redirect su launcher.log
'   per diagnosi deterministica in caso di errore.
' ==============================================================================

Option Explicit
Dim WinScriptHost, fso, scriptDir, cmdLine

Set WinScriptHost = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")

scriptDir = fso.GetParentFolderName(WScript.ScriptFullName)
WinScriptHost.CurrentDirectory = scriptDir

cmdLine = "%comspec% /c " & Chr(34) & Chr(34) & scriptDir & "\start_travel_finder.bat" & Chr(34) & " > " & Chr(34) & scriptDir & "\launcher.log" & Chr(34) & " 2>&1" & Chr(34)

WinScriptHost.Run cmdLine, 0, False

' Feedback visivo immediato: popup informativo nativo che si auto-chiude dopo 3 secondi
WinScriptHost.Popup "Travel Finder: avvio dell'applicazione in corso..." & vbCrLf & _
                    "I container Docker e l'interfaccia web si apriranno a breve.", 3, "Travel Finder", 64

Set WinScriptHost = Nothing
Set fso = Nothing
