![A4 Direct pour Windows x64, impression Bluetooth avec la Fichero 6181](docs/banniere.svg)

<p align="center">
  <strong><a href="../../releases/latest/download/A4-Direct-Windows-x64.msi">Installer pour Windows</a></strong>
  &nbsp; · &nbsp; <a href="../../releases/latest/download/A4-Direct-Windows-x64.zip">Version portable</a>
  &nbsp; · &nbsp; <a href="../../releases/latest">Notes de version</a>
  &nbsp; · &nbsp; <a href="#depannage">Dépannage</a>
</p>

**A4 Direct permet d’imprimer depuis Windows sur la Fichero, l’[imprimante thermique A4 200 DPI vendue chez Action](https://www.action.com/fr-fr/p/3216789/imprimante-thermique-fichero/)**, référence **3216789**. Déposez un PDF ou une image pour vérifier son rendu en noir et blanc, ou utilisez <kbd>Ctrl</kbd> + <kbd>P</kbd> depuis Word, votre navigateur ou une autre application.

L’impression passe par le Bluetooth du PC. Aucun compte, serveur ou abonnement n’est nécessaire.

> [!TIP]
> **200 ou 203 dpi ?** Action indique 200 DPI sur la fiche produit. [Fichero classe le modèle 6181 à 203 dpi](https://fichero.eu/en/drivers-2/), la résolution utilisée pour préparer les pages. Vérifiez le numéro de modèle. Les versions 5622 et 6897 à 300 dpi ne sont pas prises en charge.

![Aperçu d’un carnet de randonnée sur une feuille A4 avec les réglages de papier et de rendu](docs/apercu.png)

## Première impression

1. **Installez A4 Direct.** Dans les [versions du projet](../../releases/latest), téléchargez le fichier `.msi` puis ouvrez **A4 Direct** dans Démarrer. Pour la version portable, extrayez le ZIP et lancez `A4 Direct.exe`. Python n’est pas requis.
2. **Allumez la Fichero.** Activez le Bluetooth du PC et libérez la connexion sur le téléphone. Cliquez sur **Rechercher en Bluetooth**. Si plusieurs imprimantes apparaissent, sélectionnez la vôtre.
3. **Vérifiez la liaison.** **Lire l’état** affiche la disponibilité et, si elle est transmise, la charge de la batterie. Pour contrôler le sens du papier thermique et la densité, **Bande de test** imprime 31 mm de papier avec un carré de 10 mm.
4. **Déposez un fichier.** Choisissez **Feuilles** ou **Rouleau**, vérifiez l’aperçu puis cliquez sur **Imprimer**. Avec des feuilles séparées, A4 Direct attend votre confirmation entre deux pages.

| Besoin | Réglage |
| --- | --- |
| Imprimer un PDF ou une photo | PDF sans mot de passe, PNG, JPEG, BMP, WebP et TIFF. Les PDF et TIFF multipages sont acceptés. |
| Choisir les pages | Laissez **Pages** vide pour tout imprimer ou saisissez par exemple `1-3, 5`. Les copies sont assemblées dans cet ordre. |
| Obtenir un texte plus sombre | En mode **Document**, augmentez le seuil de noir. Le mode **Photo** reproduit les gris par tramage. |
| Ajuster la mise en page | Les pages paysage pivotent automatiquement. Le bouton de rotation s’applique à tout le document. Les marges s’ajoutent à la zone non imprimable. |
| Conserver le rendu | <kbd>Ctrl</kbd> + <kbd>S</kbd> exporte les pages sélectionnées dans un PDF A4 monochrome, même sans imprimante. |

## Imprimer depuis une autre application

L’option **Imprimante Windows** ajoute une file locale nommée **A4 Direct (Bluetooth)**. Elle s’appuie sur Microsoft Print to PDF. L’installeur laisse cette option désactivée.

1. Dans A4 Direct, ouvrez **Imprimante Windows → Ajouter l’imprimante**. Acceptez la demande administrateur avec le même compte Windows.
2. Gardez A4 Direct ouvert, même réduit. Dans l’application de votre choix, faites <kbd>Ctrl</kbd> + <kbd>P</kbd>, sélectionnez **A4 Direct (Bluetooth)** et choisissez le format A4.
3. Revenez dans A4 Direct et cliquez sur **Imprimer**. Si un document était déjà ouvert, utilisez **Réception Windows** pour consulter le suivant.

**Pour envoyer directement en Bluetooth**, sélectionnez la Fichero, choisissez le mode papier et fermez le document affiché. Dans **Imprimante Windows**, cliquez sur **Activer pour cette session**. Les nouveaux documents reçus lorsque l’aperçu est libre sont alors envoyés sans second clic. Ce mode s’arrête à la fermeture de l’application ou en cas d’erreur.

> [!IMPORTANT]
> Envoyez **un document à la fois** et attendez sa réception. Windows utilise un fichier PDF temporaire unique. Si A4 Direct est fermé ou si un second travail arrive trop tôt, il peut remplacer le premier. La fin du travail dans Windows indique que le PDF est créé. Vérifiez la fin du transfert dans A4 Direct.

<a id="depannage"></a>
## Dépannage

| Symptôme | À vérifier |
| --- | --- |
| La recherche ne trouve rien | Vérifiez le modèle 6181, rapprochez l’imprimante et fermez les autres clients Bluetooth, notamment sur le téléphone. |
| Le papier ressort blanc | Vérifiez le sens du papier thermique, puis essayez une bande de test avec la densité 2. |
| Un transfert s’interrompt | Vérifiez le capot, le papier et la température. Contrôlez les feuilles déjà sorties avant de relancer uniquement les pages manquantes. Aucune page incertaine n’est renvoyée automatiquement. |
| L’ajout de la file échoue | Vérifiez que Microsoft Print to PDF et le spouleur Windows sont actifs. Vous pouvez aussi enregistrer le document en PDF et l’ouvrir directement. |

La zone thermique mesure **1 632 × 2 323 points**. A4 Direct centre le contenu sans recadrage sur un support A4 de 210 × 297 mm. Chaque travail accepte jusqu’à 100 feuilles, copies comprises, avec une limite de 100 Mio par fichier et de 50 mégapixels par image.

## Confidentialité et désinstallation

Les documents sont traités sur le PC. `%LOCALAPPDATA%\A4 Direct` contient l’adresse Bluetooth mémorisée et les PDF Windows en attente. L’application retire la copie temporaire à l’ouverture réussie. Les originaux restent à leur emplacement. Si vous signalez un problème, masquez les adresses, noms de fichiers et chemins locaux.

Avant de désinstaller le logiciel, retirez sa file éventuelle dans **Imprimante Windows → Retirer l’imprimante**. Désinstallez ensuite A4 Direct via **Paramètres → Applications → Applications installées**, ou supprimez le dossier de la version portable. Les préférences et travaux en attente sont conservés dans le dossier local.

## Projet

[Compiler et tester sous Windows](docs/developpement.md) · [Guide de démarrage](Demarrage.txt) · [Historique des versions](CHANGELOG.md)

A4 Direct est un projet indépendant, sans affiliation avec Action ou Fichero. Les exécutables de cette première version ne sont pas signés numériquement.
