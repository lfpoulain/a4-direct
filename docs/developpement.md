# Développer A4 Direct

[Retour au guide](../README.md)

Le projet cible Windows x64. La compilation du MSI utilise le module [msilib de Python 3.12](https://docs.python.org/3.12/library/msilib.html), retiré à partir de Python 3.13. Utilisez Python **3.12 x64** dans un environnement isolé.

## Lancer l’application

Depuis la racine du dépôt, dans PowerShell, exécutez les commandes suivantes.

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\python.exe app.py
```

Les tests utilisent des documents créés en mémoire et des périphériques fictifs. Ils simulent les opérations de gestion de la file. Ils n’installent aucune imprimante et ne consomment pas de papier.

## Produire les distributions

```powershell
.venv\Scripts\python.exe build.py
.venv\Scripts\python.exe -m pytest -q
```

Le script fabrique l’icône, compile l’exécutable avec PyInstaller et vérifie l’ouverture d’un PDF temporaire dans l’application empaquetée avant de créer les distributions. Retrouvez les résultats dans `dist/`.

| Fichier | Usage |
| --- | --- |
| `A4-Direct-Windows-x64.msi` | Installe l’application dans le profil courant avec un raccourci Démarrer. |
| `A4-Direct-Windows-x64.zip` | Contient l’exécutable, le guide rapide et les licences des composants. |
| `SHA256SUMS.txt` | Empreintes des deux distributions. Vérification avec `Get-FileHash -Algorithm SHA256`. |

Pour une nouvelle version, modifiez `VERSION` dans [installer.py](../installer.py) et mettez à jour [l’historique](../CHANGELOG.md). Conservez le même identifiant de mise à niveau. Les fichiers de distribution se publient dans les versions GitHub, séparément des sources.

## Organisation

| Fichier | Rôle |
| --- | --- |
| [app.py](../app.py) et [widgets.py](../widgets.py) | Interface Qt, aperçu et traitement en arrière-plan. |
| [pages.py](../pages.py) | Lecture des PDF et images, orientation, conversion monochrome et export A4. |
| [fichero.py](../fichero.py) | Détection BLE, état, trame thermique et contrôle du débit par l’imprimante. |
| [spool.py](../spool.py) et [windows.ps1](../windows.ps1) | Réception du PDF local et gestion facultative de la file Windows. |
| [build.py](../build.py) et [installer.py](../installer.py) | Exécutable, archive portable, MSI et empreintes SHA-256. |

## Contrôles sur une machine de test

- Le paramètre `--check` vérifie la réception et l’ouverture d’un PDF temporaire sans Bluetooth. `--check-bluetooth` recherche un seul modèle compatible à proximité et demande son état. Ces vérifications n’impriment rien.
- Pour valider le matériel, imprimez une bande, contrôlez le carré de 10 mm et testez séparément une feuille A4 et un rouleau. Vérifiez l’arrêt en cas de perte de liaison.
- Pour valider la file facultative, gardez A4 Direct ouvert, installez la file, envoyez un document depuis une autre application et vérifiez l’aperçu. Vérifiez aussi l’envoi direct, puis retirez la file.
- La gestion de file emploie les commandes Windows [Add-PrinterPort](https://learn.microsoft.com/fr-fr/powershell/module/printmanagement/add-printerport), [Add-Printer](https://learn.microsoft.com/fr-fr/powershell/module/printmanagement/add-printer) et [Set-PrintConfiguration](https://learn.microsoft.com/fr-fr/powershell/module/printmanagement/set-printconfiguration).

## Avant de partager des modifications

Vérifiez les fichiers ajoutés avec `git diff --cached --stat`. Utilisez des documents fictifs pour les captures. Ne joignez ni PDF personnel, ni journaux Windows, ni adresses Bluetooth, ni fichiers de préférences. Les distributions sont construites à partir d’une liste explicite de fichiers.
