// The Dofus panels: team manager and class assigner, toggled over IPC
// (`qs -p <this dir> ipc call teamManager toggle`).
import Quickshell
import "modules/dofus"

ShellRoot {
    TeamManager {}
    ClassAssigner {}
}
