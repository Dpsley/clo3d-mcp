# Privacy for Pattern Desk for CLO 3D

Dpsley publishes this open-source desktop plugin. The plugin server runs on the computer that runs CLO. It reads the active garment and avatar through a local bridge and can read, write or export files in the configured workspace. Tool calls can change the active garment, save checkpoints and change the current project path.

## What leaves the computer

The server returns the results of requested tools to the connected AI client. Results can include project names, local paths, garment measurements, pattern geometry, avatar information and preview images. The client may send those results to its model provider. Check the client’s data controls before working with confidential projects.

The server has no publisher-operated backend, analytics service or account system. Dpsley receives no automatic copy of projects or tool output. Installing the lightweight GitHub version contacts GitHub and Python package infrastructure to retrieve software. The Windows submission bundle includes the server libraries locally. CLO and the AI client maintain their own connections.

## Storage and removal

Project saves, checkpoints, exports and generated previews remain on the device until removed by the user. Local bridge files coordinate requests and recovery. Stop the bridge and close the client before clearing outstanding requests. Uninstalling the plugin leaves user-created files in place. Conversation history and tool output stored by an AI client are managed through that client.

Questions can go to the [project issue tracker](https://github.com/Dpsley/clo3d-mcp/issues). Issues are public. Keep personal information, project files and private paths out of public reports.
