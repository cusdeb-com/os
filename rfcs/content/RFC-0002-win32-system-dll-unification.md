# Win32 System DLL Unification

This RFC proposes a new architecture for CDEX in which CDEX and Wine form a software stack with a clearly defined boundary between the two layers, eliminating conflicts between their system DLLs.

## Table of Contents

- [Motivation](#motivation)
- [Proposal](#proposal)
  - [Architectural Approach](#architectural-approach)
  - [System DLLs](#system-dlls)
    - [Dual Implementations](#dual-implementations)
      - [browseui.dll](#browseuidll)
      - [shdocvw.dll](#shdocvwdll)
    - [CDEX-Only](#cdex-only)
      - [rshell.dll](#rshelldll)
      - [sendmail.dll](#sendmaildll)
      - [shimgvw.dll](#shimgvwdll)
      - [themeui.dll](#themeuidll)
      - [w32time.dll](#w32timedll)
    - [Wine-Only](#wine-only)
      - [comctl32.dll](#comctl32dll)
      - [cryptext.dll](#cryptextdll)
      - [ieframe.dll](#ieframedll)
      - [msxml3.dll](#msxml3dll)
      - [shell32.dll](#shell32dll)
      - [shlwapi.dll](#shlwapidll)
      - [url.dll](#urldll)
      - [uxtheme.dll](#uxthemedll)
      - [version.dll](#versiondll)
  - [Desktop Functionality](#desktop-functionality)
    - [Shell Window Registration](#shell-window-registration)
    - [Desktop](#desktop)
      - [Launching desk.cpl](#launching-deskcpl)
      - [Changing the Desktop Wallpaper](#changing-the-desktop-wallpaper)
      - [Opening My Computer](#opening-my-computer)
      - [Folder Navigation in File Explorer](#folder-navigation-in-file-explorer)
    - [Taskbar](#taskbar)
      - [Displaying Taskbar Buttons](#displaying-taskbar-buttons)
        - [Architecture](#architecture)
        - [Shell Hook Message Dispatch](#shell-hook-message-dispatch)
        - [Shell Hook Subscriber List](#shell-hook-subscriber-list)
        - [Shell Hook Deregistration](#shell-hook-deregistration)
      - [Launching Applications from Start Menu](#launching-applications-from-start-menu)
      - [Residual Taskbar Button After Closing an Application](#residual-taskbar-button-after-closing-an-application)
      - [Notification Area](#notification-area)

## Motivation

**CDEX** is a desktop environment based on ReactOS userland components, designed to run on Unix-like operating systems through Wine.

The **Windows Shell** is the graphical shell of Windows that provides users with a desktop, a taskbar, and an interface for working with files and folders. Its counterpart in CusDeb OS is the **CDEX Shell** (CShell for short, `cshell.exe`), which is responsible for creating the full-screen desktop window and a separate taskbar window containing the **Start** menu, **Quick Launch** toolbar, and notification area, while **File Explorer** (`filebrowser.exe`) handles filesystem navigation.

ReactOS and Wine pursue different goals, but their efforts to implement the Win32 API partially overlap. Wine aims to provide the compatibility layer needed to run Windows applications on Unix-like systems, while ReactOS develops a Windows-like operating system. Both implementations of the Win32 API include system DLLs and other components. Among the DLLs through which applications access this API are shell32.dll, comctl32.dll, and many others. The primary objective of this RFC is to justify the choice of one of these sets of components. Shipping both sets would inevitably blur the boundary between the two architectural layers — CDEX and Wine — leading to confusion and requiring additional effort to avoid the unpredictable consequences of mixing their components. This RFC therefore aims to propose a single provider and justify that choice.

## Proposal

### Architectural Approach

Desktop functionality is less important to Wine than it is to ReactOS. Most of Wine's existing desktop functionality falls into the legacy category. As a result, we have a fairly advanced Wine core for running typical Windows applications, but with atrophied desktop capabilities. ReactOS, being a desktop OS, needs to actively develop these capabilities, but the project itself is progressing rather slowly. Nevertheless, this RFC proposes adopting Wine's system DLLs because Wine is the underlying component for CDEX, just as it is for any other Windows application running on CusDeb OS. Unlike a typical Windows application, however, CDEX consists of dozens of applications and applets, some of which are only loosely coupled.

The following subsections list the libraries and analyze the overlap between their implementations to determine the feasibility of switching entirely to the Wine version of each library. For some libraries, however, such a transition is not feasible. In these cases, the RFC proposes retaining the CDEX version and explicitly binding its clients (also listed in the RFC) to that library through SxS to prevent the Wine version from being inadvertently loaded during dependency resolution.

This approach applies to all libraries except shell32.dll. It is a substantial library, with extensive differences between the ReactOS and Wine implementations. Nevertheless, the transition to the Wine version must take place regardless, as shell32.dll is one of the core libraries of the Windows Shell and an integral part of the Win32 API. Applications use it to work with shell folders, shortcuts, and commands such as open. Some of the incompatibilities identified during the preparation of this RFC will be listed separately to establish sufficient compatibility with the current CDEX build and ensure that its most user-visible components remain functional. At the alpha stage, CusDeb OS can afford to sacrifice some aspects of UI/UX in favor of a robust architecture that can be scaled further.

This RFC will not provide an exhaustive list of the pitfalls of migrating to the Wine runtime environment, as compiling such a list would require completing the migration first, which would defeat the purpose of this document. The remaining functional rough edges in CDEX can be addressed gradually once all the proposals in this RFC have been implemented.

Now let's move on to the list of libraries.

### System DLLs

#### Dual Implementations

##### browseui.dll

This is a Windows Shell system library that implements the **File Explorer** window infrastructure, folder navigation, and UI elements, including the address bar and toolbars. `cshell.exe` depends on CDEX-specific functions, so CDEX must ship its own version of `browseui.dll`. At the same time, Wine must provide a system implementation for Windows applications, making it necessary to ship both versions of the library. To prevent conflicts between them, this RFC proposes binding CDEX clients to the version of `browseui.dll` shipped with CDEX through the SxS mechanism. The implementation will need to account for three aspects of SxS: DLL loading redirection, COM class activation redirection by CLSID, and ensuring that the correct activation context is active when accessing the library.

Here is the exhaustive list of clients and their binding methods.

| Client            | Binding Method |
|---|---|
| `cshell.exe`      | DLL loading redirection through the EXE manifest. |
| `filebrowser.exe` | DLL loading redirection through the EXE manifest. |
| `regedit.exe`     | COM class activation redirection through the EXE manifest. |
| `rshell.dll`      | Static import redirection through the DLL manifest (resource ID 2). |
| `sysdm.cpl`       | COM class activation redirection through the applet manifest (resource ID 123). |
| `shdocvw.dll`     | Further investigation is required. |

##### shdocvw.dll

This is a Windows Shell system library that provides COM components for **File Explorer**. `cshell.exe` dynamically loads `shdocvw.dll` through `LoadLibraryW()`, while CDEX's `browseui.dll` statically imports the `AddUrlToFavorites()` function from it. CDEX must therefore ship its own version of `shdocvw.dll` for its clients. At the same time, Wine must provide its own version of `shdocvw.dll` to ensure compatibility with Windows applications that use the COM components it provides, making it necessary to ship both versions of the library.

Here is the exhaustive list of clients and their binding methods.

| Client         | Binding Method |
|---|---|
| `cshell.exe`   | DLL loading redirection through the EXE manifest. |
| `inetcpl.cpl`  | DLL loading redirection through the applet manifest (resource ID 123). |
| `browseui.dll` | Further investigation is required. |

#### CDEX-Only

##### rshell.dll

This is a ReactOS-specific shell library that implements components of the **Start** menu and **Quick Launch** toolbar, along with their associated COM classes. CDEX uses it to implement taskbar functionality.

Wine has no library of the same name.

##### sendmail.dll

This is a CShell extension that implements the `DeskLinkDropHandler` COM class for the **Send To** → **Desktop** (create shortcut) command.

Wine provides neither a library of the same name nor an implementation of this COM class.

##### shimgvw.dll

This is a CShell extension that implements CDEX's built-in image viewer, which is launched through `rundll32.exe` when opening image files.

Wine has no library of the same name.

##### themeui.dll

This is a CDEX resource library containing icons for `.theme` and `.msstyles` files, as well as localized names of classic color schemes and UI element sizes.

Wine has no library of the same name.

##### w32time.dll

This is a **Windows Time** service library responsible for synchronizing the system clock via **NTP**. In CDEX, the `timedate.cpl` applet uses it through the `W32TimeSyncNow()` function.

Wine has no library of the same name.

#### Wine-Only

##### comctl32.dll

The **Common Controls Library** is a Win32 system library that implements standard UI controls, including **ListView**, **TreeView**, **Toolbar**, and **ReBar**.

Wine's `comctl32.dll` was already used in **Alpha 1**, so the compatibility of CDEX with Wine's implementations (v5 and v6) has stood the test of time. This RFC therefore proposes continuing to ship only the Wine versions.

##### cryptext.dll

This is a Windows Shell extension for handling digital certificate files, specifically for opening `.cer` files and displaying certificate information.

Wine implements both functions exported by the CDEX version of `cryptext.dll` — `CryptExtOpenCER()` and `CryptExtOpenCERW()`. Their implementations are nearly identical, so this RFC proposes shipping only the Wine version.

##### ieframe.dll

This is a Windows system library that provides COM components for displaying web pages, handling Internet shortcuts, and managing browsing history.

Wine provides all seven exports of the CDEX version and implements four of its five COM classes. The missing `CLSID_Internet` represents the virtual Internet folder, which is currently hidden in CDEX. This RFC therefore proposes shipping only the Wine version and deferring the porting of `CLSID_Internet` until at least the later alpha releases.

##### msxml3.dll

**Microsoft XML Core Services** is a system library for processing XML documents, performing XSLT transformations, and making HTTP requests through COM interfaces.

Both versions provide the same set of 52 COM classes. None of the CDEX components directly import this library. This RFC therefore proposes shipping only the Wine version. However, there is one detail to consider: CDEX also uses this library as a source of icons for `.xml` and `.xsl` files. The XML and XSL file icon resources must therefore first be ported from ReactOS to Wine's `msxml3.dll`, and the corresponding file associations in the CDEX registry must be updated.

The CDEX source tree contains two icons: `res/128.ico` (XML files) and `res/129.ico` (XSL files). These need to be ported to Wine and added to the `rsrc.rc` file of `msxml3.dll`. The generation of the DefaultIcon registry values must then be updated as follows:

| Class     | New Value |
|---|---|
| `xmlfile` | `%SystemRoot%\system32\msxml3.dll,0` |
| `xslfile` | `%SystemRoot%\system32\msxml3.dll,1` |

##### shell32.dll

As mentioned above, this is one of the core system libraries of the Windows Shell, providing functionality for working with shell folders, shortcuts, and context menus, as well as launching applications. This RFC proposes switching to the Wine version of `shell32.dll` despite the substantial differences between the ReactOS and Wine implementations. The changes required for this transition are described in the [Desktop Functionality](#desktop-functionality) section.

##### shlwapi.dll

The **Shell Lightweight Utility Library** is a Windows Shell system library that provides helper functions for working with strings, file paths, URLs, the registry, file associations, and COM components. There is substantial overlap between the two implementations.

The ReactOS version of `shlwapi.dll` implements `SHGetViewStatePropertyBag()`, allowing folder settings to be properly saved and retrieved, whereas the Wine version provides this function only as a stub. Nevertheless, this RFC proposes deferring the porting of this function from ReactOS to Wine for now.

##### url.dll

This is a Windows system library for handling URLs and opening them through the shell.

Both versions export the same 20 functions. The main functional difference lies in `OpenURL()` and `OpenURLA()`, which call `ShellExecuteA()` in CDEX but are stubs in Wine. This RFC therefore proposes shipping only the Wine version, after porting the `OpenURLA()` implementation from ReactOS's `url.dll` to Wine.

The CDEX registry also specifies `DefaultIcon = C:\reactos\url.dll,0` for the `InternetShortcut` class, so **File Explorer** extracts the icon from this DLL. The Wine version lacks this resource, so this RFC proposes adding `res/102.ico` as a resource to Wine's `url.dll` and changing `DefaultIcon` to `%SystemRoot%\System32\url.dll,0`. This will preserve the standard file association without requiring a separate icon file.

##### uxtheme.dll

This is a Win32 system library responsible for applying visual styles (`.msstyles`) and rendering UI elements according to the active theme.

Wine implements 48 of the 49 exports of the CDEX version. The `OpenThemeDataFromFile()` function (ordinal 16), used by the `desk.cpl` applet to preview themes, is a stub in Wine. This RFC therefore proposes porting this function from ReactOS to Wine and shipping only the Wine version of the library.

##### version.dll

This is a Win32 system library for retrieving file version information from `VERSIONINFO` resources.

Wine implements all 16 functions exported by the CDEX version, so this RFC proposes shipping only the Wine version.

### Desktop Functionality

#### Shell Window Registration

Wine automatically launches its own `explorer.exe /desktop`, which registers its window as the shell window through `set_shell_window()`. On startup, CShell checks whether a shell already exists. If one does, CShell switches to **File Explorer** launch mode, so neither the desktop nor the taskbar is created.

Wine needs to be modified to leave this role available for CDEX. The change can be trivial. For example, the call to `set_shell_window()` in `src/programs/explorer/desktop.c` can be made conditional:

```c
if (enable_shell)
    set_shell_window( hwnd );
```

This would preserve the ability to use Wine's own shell outside CDEX. To do so, it would be sufficient to run `wine explorer /desktop=shell`, in which case `enable_shell` would default to `TRUE`.

#### Desktop

As mentioned above, the differences between the ReactOS and Wine versions of `shell32.dll` are substantial, but the migration must take place regardless. To make this transition smoother, let's look at several issues identified during the preparation of this RFC that it proposes addressing.

##### Launching desk.cpl

Two errors occur when launching the desk.cpl applet to configure the desktop, but first, a little theory.

The CDEX desktop displays the desktop folder through `ShellView` — the same mechanism used in regular folder windows. In other words, the desktop relies on the same underlying display mechanisms as a regular folder window. On startup, `cshell.exe` creates a desktop window of the `Progman` Win32 class, with a `ShellView` child window inside it. To distinguish the desktop from a regular folder, the `FWF_DESKTOP` flag is passed to `ShellView` when its window is created.

Now, let's look at the bugs:
1. The applet should launch when the user right-clicks an empty area of the desktop and selects **Properties** from the context menu. However, the applet fails to launch because the `ShellView` of the `Progman` window always passes `desktop = FALSE` when creating the background context menu. As a result, when **Properties** is selected, the handler treats the background as that of a regular folder and enters the `FIXME` branch instead of launching `desk.cpl`.
2. The entire command `rundll32.exe shell32.dll,Control_RunDLL desk.cpl` is passed to `ShellExecuteA()` as the executable name. As a result, Wine attempts to find a file whose name matches the entire command. The executable name (`rundll32.exe`) and its arguments need to be passed separately.

##### Changing the Desktop Wallpaper

Now let's return to the `Progman` window and its child windows — `ListView` and `ShellView`. Desktop icons are displayed by `ListView` on top of `ShellView`.

The `desk.cpl` applet is responsible for changing the desktop background. When **Apply** is clicked, the applet saves the wallpaper setting and broadcasts `WM_SETTINGCHANGE`. `Progman` receives this message and forwards it to its `ShellView`. Wine's `ShellView` has no dedicated handler for `WM_SETTINGCHANGE`, so it does not request a background redraw in response to this message. Additionally, in Wine's original implementation, the `ListView` background is opaque, so it must also be made transparent to allow the wallpaper to show through.

This RFC proposes implementing this missing functionality at the current stage.

##### Opening My Computer

Double-clicking **My Computer** on the desktop does not launch **File Explorer**.

Double-clicks on folder icons are handled by `ShellView`, a child window of `Progman`. In Wine's original implementation, the `ShellView_OpenSelectedItems` handler calls `ShellExecuteExW()` only for objects without the `SFGAO_FOLDER` flag. **My Computer** has this flag set, so double-clicking its icon never triggers the launch of **File Explorer**.

##### Folder Navigation in File Explorer

Double-clicking folders and drives in **File Explorer**, including the `C:` drive in **My Computer**, does not navigate into them.

In Wine, when a folder is double-clicked, `ShellView` attempts to delegate its opening to the **File Explorer** controller object through the `ICommDlgBrowser` COM interface. However, CDEX's `CShellBrowser` does not implement this interface. CDEX therefore needs to be adapted to Wine's `ShellView` implementation by adding support for `ICommDlgBrowser` to `CShellBrowser`.

#### Taskbar

##### Displaying Taskbar Buttons

Taskbar buttons representing open application windows are not displayed because a couple of functions essential to this functionality are stubs in Wine, even though all the underlying infrastructure is already in place. The required changes are therefore minimal and lie at the intersection of `shell32.dll`, `user32.dll`, and `win32u.dll`. But first, a little theory.

###### Architecture

The main taskbar window has the Win32 class `Shell_TrayWnd`, which can be a little misleading because, in addition to the notification area (tray) with its clock, it also contains the **Start** button, the **Quick Launch** toolbar, and the taskbar button area.

`Shell_TrayWnd` is a composite window consisting of several child windows, some of which have child windows of their own. Here is the hierarchy of windows that make up the main taskbar window.

<pre>
Shell_TrayWnd
│
├── Button                     (Start button)
│
├── ReBarWindow32              (Taskbar bands)
│   │
│   ├── ToolbarWindow32        (Quick Launch)
│   │
│   └── <strong>MSTaskSwWClass</strong>         (Task switcher)
│       │
│       └── <strong>MSTaskListWClass</strong>   (Taskbar buttons)
│
└── TrayNotifyWnd              (Notification area)
    │
    ├── SysPager               (Notification icon container)
    │   │
    │   └── ToolbarWindow32    (Notification icons)
    │
    └── TrayClockWClass        (Clock)
</pre>

All the names in this diagram are Win32 class names. Only those relevant to displaying taskbar buttons are shown in bold.

On the CDEX side, the `MSTaskSwWClass` window, which manages taskbar buttons, calls `RegisterShellHook(hwnd, 3)`, which is a stub in Wine's `shell32.dll`. `MSTaskSwWClass` passes its own window handle via `hwnd` to subscribe to events related to the appearance and disappearance of application windows and receive notifications in the form of **SHELLHOOK** messages. Thus, when a window is opened, closed or hidden, activated, or its title changes, the taskbar *expects* to receive **SHELLHOOK** messages carrying the corresponding event code — `HSHELL_WINDOWCREATED`, `HSHELL_WINDOWDESTROYED`, `HSHELL_WINDOWACTIVATED`, or `HSHELL_REDRAW`. There are actually more **SHELLHOOK** event types, but only these four are relevant to the task at hand.

As for the value `3` passed to `RegisterShellHook()`, it specifies the function's operating mode. Wine already defines the corresponding constant, `RSH_REGISTER_TASKMAN`. In this mode, `RegisterShellHook()` is responsible for registering the `MSTaskSwWClass` window as `Taskman` and subscribing it to events related to the appearance and disappearance of application windows. Two functions are used for this purpose: `RegisterShellHookWindow()` (also a stub in Wine) and `SetTaskmanWindow()` (already implemented). Subscribing to these events is an obvious requirement for solving the original problem, whereas registering the window as `Taskman` is a convention between the shell and the windowing subsystem that must be respected. This allows other desktop environment components to locate the taskbar through `GetTaskmanWindow()`.

For now, implementing `RegisterShellHook()` only requires support for the `RSH_REGISTER_TASKMAN` mode. Thus, the simplest implementation of `RegisterShellHook()` would look like this:

```c
BOOL WINAPI RegisterShellHook(
        HWND hWnd,
        DWORD dwType)
{
    TRACE( "(%p, %#lx)\n", hWnd, dwType );

    switch (dwType)
    {
    case RSH_REGISTER_TASKMAN:
        if (!RegisterShellHookWindow( hWnd ))
            return FALSE;

        SetTaskmanWindow( hWnd );
        return TRUE;
    default:
        FIXME( "unsupported hook type %#lx\n", dwType );
        return FALSE;
    }
}
```

###### Shell Hook Message Dispatch

Wine also lacks a mechanism for dispatching **SHELLHOOK** messages to subscribed windows, particularly the window of the `MSTaskSwWClass` Win32 class. As mentioned above, the taskbar *expects* to receive **SHELLHOOK** messages when window states change. However, even if the `MSTaskSwWClass` window subscribes to these notifications, there is currently no mechanism to deliver them. Nevertheless, this window in CDEX already has an `OnShellHook` handler, and Wineserver already provides the `post_message()` function, which places a message in the queue of the thread that owns the recipient window. Thus, the missing component is the message dispatch function.

To implement this function, we need to delve a little deeper into the theory. All windows subscribed to **SHELLHOOK** messages are stored in a *doubly linked list*. Wine provides the generic `LIST_FOR_EACH_ENTRY` macro for traversing linked lists, which should be used to iterate over all subscribers and dispatch messages to them.

Suppose the new function is called `post_shell_hook()`. Whenever the state of a particular window changes somewhere in the code, this function should take a pointer to that window of type `struct window *` and dispatch a **SHELLHOOK** message carrying the appropriate event code to all subscribers. For example:

```c
post_shell_hook( win, HSHELL_WINDOWDESTROYED );
```

Through the window, in this case `win`, we can access the desktop it belongs to and, in turn, the doubly linked list of windows subscribed to **SHELLHOOK** messages. Thus, `&win->desktop->shell_hook_windows` points to the head of this list. In most cases, the list will contain only one entry — the window of the `MSTaskSwWClass` Win32 class.

Here is what post_shell_hook() might look like:

```c
static void post_shell_hook( struct window *win, unsigned int code )
{
    struct window *listener;

    LIST_FOR_EACH_ENTRY( listener, &win->desktop->shell_hook_windows, struct window, shell_hook_entry )
        post_message( listener->handle, shell_hook_atom, code, win->handle );
}
```

###### Shell Hook Subscriber List

In the simplest implementation of a doubly linked list, a structure contains `next` and `prev` fields that point to neighboring structures of the same type. Wine's doubly linked lists, however, are slightly more sophisticated to allow them to be handled uniformly, including traversal using the `LIST_FOR_EACH_ENTRY` macro. One of the structure's fields serves as a list node. This field can have any name, but its type must be `struct list`. Structures are linked through these embedded nodes. When traversing the list, we can subtract the offset of each node within its containing structure from the node's address to obtain a pointer to the beginning of that structure. In `struct window`, the `shell_hook_entry` field serves as the node in the list of subscribers.

This is why the `LIST_FOR_EACH_ENTRY` macro in the code snippet above takes four arguments:
1. The pointer variable `listener`, which the macro sets on each iteration to point to a window subscribed to **SHELLHOOK** messages.
2. A pointer to the head of the list — `&win->desktop->shell_hook_windows`.
3. The type of the structure in which the list node is embedded — `struct window`.
4. The name of the field that serves as the list node — `shell_hook_entry`.

###### Shell Hook Deregistration

There is another function that is also a stub — DeregisterShellHookWindow(). It is the counterpart to RegisterShellHookWindow() and reverses its effect. To simplify the task, this RFC proposes **not** implementing it. Wineserver automatically removes the subscription, so a separate implementation of `DeregisterShellHookWindow()` is not required for the taskbar to function within its current lifecycle. During normal session termination, CDEX saves the taskbar settings and shuts down without calling `DeregisterShellHookWindow()`. This call can be reproduced in a test by manually sending `WM_APP_TRAYDESTROY` to the `Shell_TrayWnd` window, causing CDEX to destroy the taskbar and its child windows.

##### Launching Applications from Start Menu

Applications represented by .lnk shortcuts in the Start menu fail to launch.

Start menu items can be `.lnk` shortcuts, some of which point to applications. When launching a shortcut, CDEX requests the default command through `IContextMenu::QueryContextMenu()` with the `CMF_DEFAULTONLY` flag. The COM class of the context menu handler for `.lnk` files is `CLSID_ShellLink`. When processing `CMF_DEFAULTONLY`, the shell identifies the handler's CLSID and checks the `HKEY_CLASSES_ROOT\CLSID\{handler CLSID}\shellex\MayChangeDefaultMenu` registry key to determine whether it needs to query the handler for the default command. The presence of `MayChangeDefaultMenu` indicates that the handler can define or change the default command. The shell must therefore create and initialize an instance of the `CLSID_ShellLink` COM class, obtain its `IContextMenu` interface, call `QueryContextMenu()`, retrieve the **Open** command, and execute it through `InvokeCommand()` to launch the application pointed to by the shortcut.

In Wine's original implementation, the presence of `MayChangeDefaultMenu` is ignored when processing `CMF_DEFAULTONLY`, so the shell does not query `CLSID_ShellLink` for the default command, and the application fails to launch. This RFC therefore proposes bringing Wine's handling of `CMF_DEFAULTONLY` in line with ReactOS by adding support for context menu handlers registered with `MayChangeDefaultMenu`.

##### Residual Taskbar Button After Closing an Application

There is a minor bug in `comctl32.dll`. The `ReBarWindow32` window, which hosts the taskbar bands, including the one containing the taskbar buttons, can have a transparent background. For example, the Mizu theme specifies `BgType = None` for `TaskBar::Rebar`. The background visible through it is drawn by its parent window, `Shell_TrayWnd`.

In ReactOS, when a taskbar button is removed, `ReBarWindow32` checks whether its background is transparent and, if so, calls `DrawThemeParentBackground()` to have the parent window draw it. In Wine's original implementation, however, `ReBarWindow32` calls `DrawThemeBackground()` for each taskbar band. With `BgType = None`, the function returns `S_OK` and leaves the pixels unchanged. As a result, a rendering artifact remains on the taskbar — the image of the removed taskbar button corresponding to the closed application window.

To fix this, this RFC proposes bringing the behavior of Wine's `ReBarWindow32` in line with that of ReactOS.

##### Notification Area

Like the taskbar button area, the notification area (tray) is also part of the `Shell_TrayWnd` window (see the diagram in the [Architecture](#architecture) of **Taskbar** section). Applications use the `Shell_NotifyIconW()` function provided by `shell32.dll` to add icons to or remove them from the tray. The CDEX taskbar expects applications to pass an icon handle (HICON) to this function as part of the `NOTIFYICONDATAW` structure. In Windows, as in ReactOS, `Shell_NotifyIconW()` in turn packs the received data into a `TRAYNOTIFYDATAW` structure and sends it to the `Shell_TrayWnd` window via a `WM_COPYDATA` message. This serves as a kind of internal protocol for communication between applications and the notification area. However, Wine does not support passing HICON between processes and instead uses a workaround that CDEX is unaware of. As a result, when running under Wine, the CDEX notification area cannot handle requests from applications to add icons.

The workaround involves Wine using its own internal IPC protocol to transmit the icon's bitmap data and associated metadata instead of the HICON handle passed in Windows. Upon receiving an HICON from an application as part of the `NOTIFYICONDATAW` structure, `Shell_NotifyIconW()` internally retrieves the icon's bitmap data using `GetIconInfo()` and `GetBitmapBits()`, packs it together with the metadata and other necessary data into a `notify_data` structure, and sends it to the `Shell_TrayWnd` window via a `WM_COPYDATA` message using `SendMessageTimeoutW()`. Thus, to make the CDEX tray work with Wine, it needs to recognize Wine's notification format in `WM_COPYDATA` messages, extract the icon's bitmap data and associated metadata, create its own icon objects from this data, and manage their lifecycle.

Adapting the CDEX taskbar to handle data in Wine's format and reconstruct icon objects from it is essentially a localized solution. From an architectural standpoint, it would be preferable to reproduce the behavior of Windows in Wine. However, fully supporting the use of icon handles across processes would require more extensive changes to Wine, so this RFC proposes deferring it for now.
