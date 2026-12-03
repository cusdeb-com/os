/*
 * Protocol v2 uses newline-delimited ASCII on stdin/stdout.
 * Bridge -> helper: SET <id> <hex ICO> <hex UTF-8 tooltip> or DELETE <id>.
 * Helper -> bridge: HELLO 2 <icon width> <icon height>, RESULT <SET|DELETE> <id> <0|1>, or
 *                 EVENT <id> <CONTEXT|ACTIVATE> <x> <y>.
 * IDs are 1..65535, tooltips are at most 127 UTF-16 units, and each line
 * is at most 16 KiB. stderr is reserved for diagnostics.
 * The helper retries tray requests until Explorer applies the desired state.
 */
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <shellapi.h>
#include <ctype.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define TRAY_CALLBACK (WM_APP + 1)
#define HELPER_COMMAND (WM_APP + 2)
#define HELPER_EOF (WM_APP + 3)
#define RETRY_TIMER 1
#define RETRY_INTERVAL 1000
#define MAX_LINE (16 * 1024 + 1)

struct tray_item
{
    NOTIFYICONDATAW icon;
    BOOL registered;
    BOOL add_attempted;
    BOOL deleting;
    struct tray_item *next;
};

static struct tray_item *items;
static UINT taskbar_created;
static HWND active_tray;
static BOOL retry_timer_running;
static BOOL (WINAPI *notify_icon_to_tray)(HWND, DWORD, PNOTIFYICONDATAW);

static BOOL CALLBACK find_cdex_tray(HWND tray, LPARAM result)
{
    DWORD pid, size = MAX_PATH;
    WCHAR path[MAX_PATH], class_name[32];
    const WCHAR *name;
    HANDLE process;
    BOOL valid = FALSE;

    if (GetClassNameW(tray, class_name, ARRAYSIZE(class_name)) &&
        !wcscmp(class_name, L"Shell_TrayWnd") && GetWindowThreadProcessId(tray, &pid) &&
        (process = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, FALSE, pid)))
    {
        if (QueryFullProcessImageNameW(process, 0, path, &size))
        {
            name = wcsrchr(path, L'\\');
            valid = !_wcsicmp(name ? name + 1 : path, L"reactos-explorer.exe");
        }
        CloseHandle(process);
    }
    if (valid) *(HWND *)result = tray;
    return !valid;
}

static HWND find_tray(void)
{
    HWND tray = NULL;
    EnumWindows(find_cdex_tray, (LPARAM)&tray);
    if (tray != active_tray)
    {
        struct tray_item *item;
        for (item = items; item; item = item->next)
        {
            item->registered = FALSE;
            item->add_attempted = FALSE;
        }
        active_tray = tray;
    }
    return tray;
}

static void update_retry_timer(HWND window)
{
    struct tray_item *item;
    for (item = items; item; item = item->next)
        if (item->deleting || !item->registered) break;
    if (item && !retry_timer_running)
        retry_timer_running = SetTimer(window, RETRY_TIMER, RETRY_INTERVAL, NULL) != 0;
    else if (!item && retry_timer_running)
    {
        KillTimer(window, RETRY_TIMER);
        retry_timer_running = FALSE;
    }
}

static BOOL delete_from_tray(HWND tray, struct tray_item *item)
{
    NOTIFYICONDATAW data = item->icon;
    data.uFlags = 0;
    if (!tray || !item->add_attempted) return TRUE;
    /* Explorer returns FALSE for a missing icon. A transport failure leaves it unknown. */
    if (!notify_icon_to_tray(tray, NIM_DELETE, &data) && GetLastError() != ERROR_SUCCESS)
        return FALSE;
    item->add_attempted = FALSE;
    return TRUE;
}

static BOOL set_item(HWND tray, struct tray_item *item, BOOL revalidate)
{
    NOTIFYICONDATAW data;
    BOOL registered = item->registered;
    item->registered = FALSE;
    if (!tray) return FALSE;
    if (item->add_attempted)
    {
        if (notify_icon_to_tray(tray, NIM_MODIFY, &item->icon))
        {
            if (registered && !revalidate)
            {
                item->registered = TRUE;
                return TRUE;
            }
            goto set_version;
        }
        if (GetLastError() != ERROR_SUCCESS) return FALSE;
    }
    item->add_attempted = TRUE;
    if (!notify_icon_to_tray(tray, NIM_ADD, &item->icon)) return FALSE;

set_version:
    data = item->icon;
    data.uVersion = NOTIFYICON_VERSION_4;
    data.uFlags = 0;
    if (!notify_icon_to_tray(tray, NIM_SETVERSION, &data))
    {
        fprintf(stderr, "Could not set callback version for tray icon %u\n", item->icon.uID);
        delete_from_tray(tray, item);
        return FALSE;
    }
    item->registered = TRUE;
    return TRUE;
}

static void send_result(const char *operation, UINT id, BOOL success)
{
    printf("RESULT %s %u %u\n", operation, id, success ? 1 : 0);
    fflush(stdout);
}

static void remove_item(struct tray_item **cursor)
{
    struct tray_item *item = *cursor;
    *cursor = item->next;
    DestroyIcon(item->icon.hIcon);
    free(item);
}

static void sync_items(HWND window, BOOL revalidate)
{
    struct tray_item **cursor = &items;
    HWND tray = find_tray();
    while (*cursor)
    {
        struct tray_item *item = *cursor;
        if (item->deleting)
        {
            if (delete_from_tray(tray, item))
            {
                send_result("DELETE", item->icon.uID, TRUE);
                remove_item(cursor);
                continue;
            }
        }
        else if (tray && (revalidate || !item->registered) && set_item(tray, item, revalidate))
            send_result("SET", item->icon.uID, TRUE);
        cursor = &item->next;
    }
    update_retry_timer(window);
}

static void set_tooltip(NOTIFYICONDATAW *icon, const unsigned char *text, size_t length)
{
    icon->szTip[0] = L'\0';
    while (length)
    {
        int written = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS,
                                          (const char *)text, (int)length,
                                          icon->szTip, ARRAYSIZE(icon->szTip) - 1);
        if (written)
        {
            icon->szTip[written] = L'\0';
            return;
        }
        --length;
        while (length && (text[length] & 0xc0) == 0x80)
            --length;
    }
    icon->szTip[0] = L'\0';
}

static unsigned char *unhex(const char *text, size_t *size)
{
    size_t i, length = strlen(text);
    unsigned char *result;
    if (length % 2 || length > MAX_LINE - 1) return NULL;
    result = malloc(length / 2 + 1);
    if (!result) return NULL;
    for (i = 0; i < length; i += 2)
    {
        unsigned int value;
        char pair[3] = {text[i], text[i + 1], 0};
        if (!isxdigit((unsigned char)pair[0]) || !isxdigit((unsigned char)pair[1]) ||
            sscanf(pair, "%x", &value) != 1) { free(result); return NULL; }
        result[i / 2] = value;
    }
    *size = length / 2;
    result[*size] = 0;
    return result;
}

static HICON icon_from_ico(const unsigned char *data, size_t size)
{
    DWORD bytes, offset;
    if (size < 22 || data[0] || data[1] || data[2] != 1 || data[3] ||
        !data[4] || data[5]) return NULL;
    memcpy(&bytes, data + 14, sizeof(bytes));
    memcpy(&offset, data + 18, sizeof(offset));
    if (offset > size || bytes > size - offset || !bytes) return NULL;
    return CreateIconFromResourceEx((PBYTE)data + offset, bytes, TRUE, 0x00030000,
                                    0, 0, 0);
}

static void handle_command(HWND window, char *line)
{
    char *action, *id_text, *image_text, *tip_text, *end;
    unsigned long id;
    struct tray_item **cursor, *item;
    action = strtok(line, " \r\n");
    id_text = strtok(NULL, " \r\n");
    if (!action || !id_text) return;
    id = strtoul(id_text, &end, 10);
    if (*end || !id || id > 65535) return;
    for (cursor = &items; *cursor && (*cursor)->icon.uID != id; cursor = &(*cursor)->next) {}
    item = *cursor;
    if (!strcmp(action, "DELETE"))
    {
        if (!item || delete_from_tray(find_tray(), item))
        {
            if (item) remove_item(cursor);
            send_result("DELETE", (UINT)id, TRUE);
        }
        else
            item->deleting = TRUE;
        update_retry_timer(window);
        return;
    }
    if (!strcmp(action, "SET"))
    {
        unsigned char *image, *tip;
        size_t image_size, tip_size;
        HICON icon;
        image_text = strtok(NULL, " \r\n");
        tip_text = strtok(NULL, " \r\n");
        if (!image_text || !tip_text) return;
        image = unhex(image_text, &image_size);
        tip = unhex(!strcmp(tip_text, "-") ? "" : tip_text, &tip_size);
        if (!image || !tip) { free(image); free(tip); return; }
        icon = icon_from_ico(image, image_size);
        free(image);
        if (!icon)
        {
            free(tip);
            fprintf(stderr, "Invalid icon for %lu\n", id);
            send_result("SET", (UINT)id, FALSE);
            return;
        }
        if (!item)
        {
            item = calloc(1, sizeof(*item));
            if (!item)
            {
                DestroyIcon(icon);
                free(tip);
                send_result("SET", (UINT)id, FALSE);
                return;
            }
            item->icon.cbSize = sizeof(item->icon);
            item->icon.hWnd = window;
            item->icon.uID = id;
            item->icon.uCallbackMessage = TRAY_CALLBACK;
            item->next = items;
            items = item;
        }
        if (item->icon.hIcon) DestroyIcon(item->icon.hIcon);
        item->icon.hIcon = icon;
        item->deleting = FALSE;
        item->icon.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP | NIF_SHOWTIP;
        set_tooltip(&item->icon, tip, tip_size);
        free(tip);
        if (set_item(find_tray(), item, FALSE))
            send_result("SET", (UINT)id, TRUE);
        update_retry_timer(window);
    }
}

static DWORD WINAPI read_commands(void *argument)
{
    HWND window = argument;
    char *line = malloc(MAX_LINE);
    if (!line) { PostMessageW(window, HELPER_EOF, 0, 0); return 1; }
    while (fgets(line, MAX_LINE, stdin))
    {
        char *copy;
        if (!strchr(line, '\n')) { fprintf(stderr, "Tray command too long\n"); break; }
        copy = _strdup(line);
        if (!copy || !PostMessageW(window, HELPER_COMMAND, 0, (LPARAM)copy))
        { free(copy); break; }
    }
    free(line);
    PostMessageW(window, HELPER_EOF, 0, 0);
    return 0;
}

static LRESULT CALLBACK window_proc(HWND window, UINT message, WPARAM wparam, LPARAM lparam)
{
    if (message == taskbar_created && taskbar_created)
    {
        sync_items(window, TRUE);
        return 0;
    }
    if (message == WM_TIMER && wparam == RETRY_TIMER)
    {
        sync_items(window, FALSE);
        return 0;
    }
    if (message == TRAY_CALLBACK)
    {
        UINT event = LOWORD(lparam), id = HIWORD(lparam);
        struct tray_item *item;
        for (item = items; item && item->icon.uID != id; item = item->next) {}
        if (item && item->registered && !item->deleting &&
            (event == NIN_SELECT || event == NIN_KEYSELECT || event == WM_CONTEXTMENU))
        {
            POINT point = {(SHORT)LOWORD(wparam), (SHORT)HIWORD(wparam)};
            printf("EVENT %u %s %ld %ld\n", id,
                   event == WM_CONTEXTMENU ? "CONTEXT" : "ACTIVATE", point.x, point.y);
            fflush(stdout);
        }
        return 0;
    }
    if (message == HELPER_COMMAND) { char *line = (char *)lparam; handle_command(window, line); free(line); return 0; }
    if (message == HELPER_EOF)
    {
        HWND tray = find_tray();
        while (items && delete_from_tray(tray, items)) remove_item(&items);
        PostQuitMessage(0);
        return 0;
    }
    return DefWindowProcW(window, message, wparam, lparam);
}

int WINAPI wWinMain(HINSTANCE instance, HINSTANCE previous, PWSTR command_line, int show)
{
    WNDCLASSW cls = {0};
    HWND window;
    HANDLE thread;
    HMODULE shell32;
    MSG message;
    (void)previous; (void)command_line; (void)show;
    shell32 = LoadLibraryW(L"shell32.dll");
    if (shell32)
        notify_icon_to_tray = (void *)GetProcAddress(shell32, "wine_notify_icon_to_tray");
    if (!notify_icon_to_tray)
    {
        fprintf(stderr, "Wine tray interface is unavailable\n");
        return 1;
    }
    cls.lpfnWndProc = window_proc;
    cls.hInstance = instance;
    cls.lpszClassName = L"CDEXSniTrayHost";
    if (!RegisterClassW(&cls)) return 1;
    taskbar_created = RegisterWindowMessageW(L"TaskbarCreated");
    window = CreateWindowW(cls.lpszClassName, L"CDEX SNI tray host", 0, 0, 0, 0, 0,
                           NULL, NULL, instance, NULL);
    if (!window) return 2;
    thread = CreateThread(NULL, 0, read_commands, window, 0, NULL);
    if (!thread) return 3;
    CloseHandle(thread);
    printf("HELLO 2 %d %d\n", GetSystemMetrics(SM_CXSMICON), GetSystemMetrics(SM_CYSMICON));
    fflush(stdout);
    while (GetMessageW(&message, NULL, 0, 0) > 0)
    { TranslateMessage(&message); DispatchMessageW(&message); }
    return 0;
}
