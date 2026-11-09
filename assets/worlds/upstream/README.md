# Official complete_apartment source

`complete_apartment.wbt` is the unmodified Webots **R2025a** sample downloaded from:

https://github.com/cyberbotics/webots/blob/R2025a/projects/samples/environments/indoor/worlds/complete_apartment.wbt

SHA-256: `e1d2abd9a73e30bd718499a706781178b6e227efc17851abd88e4022b1d5578a`.

`scripts/import_complete_apartment.py` prepares the runnable copy one directory above. It resolves `webots://` URLs to R2025a resources, adds the course robot and wheel contact properties/random seed, and preserves the official environment from Viewpoint onward. Doors retain their original state and dimensions; furniture and room geometry are not simplified.

Referenced Webots objects remain upstream assets, used with Webots under their upstream licenses: https://cyberbotics.com/webots_assets_license . This project does not relicense those assets.
