cmake_minimum_required(VERSION 3.16)
project(xembedsniproxy VERSION 6.3.6 LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_AUTOMOC ON)

find_package(ECM REQUIRED NO_MODULE)
list(APPEND CMAKE_MODULE_PATH "${ECM_MODULE_PATH}")
include(ECMQtDeclareLoggingCategory)

find_package(Qt6 REQUIRED COMPONENTS Core DBus Gui)
find_package(KF6CoreAddons REQUIRED)
find_package(KF6Crash REQUIRED)
find_package(KF6DBusAddons REQUIRED)
find_package(KF6WindowSystem REQUIRED)
find_package(X11 REQUIRED COMPONENTS Xtst)
find_package(XCB REQUIRED COMPONENTS XCB XFIXES DAMAGE COMPOSITE RANDR SHM UTIL IMAGE SHAPE)

set(proxy_dir "${CMAKE_CURRENT_SOURCE_DIR}/src/xembed-sni-proxy")
set(proxy_sources
    "${proxy_dir}/main.cpp"
    "${proxy_dir}/fdoselectionmanager.cpp"
    "${proxy_dir}/snidbus.cpp"
    "${proxy_dir}/sniproxy.cpp"
    "${proxy_dir}/xtestsender.cpp"
)
qt_add_dbus_adaptor(proxy_sources "${proxy_dir}/org.kde.StatusNotifierItem.xml" sniproxy.h SNIProxy)
qt_add_dbus_interface(proxy_sources "${proxy_dir}/org.kde.StatusNotifierWatcher.xml" statusnotifierwatcher_interface)
ecm_qt_declare_logging_category(proxy_sources
    HEADER debug.h
    IDENTIFIER SNIPROXY
    CATEGORY_NAME kde.xembedsniproxy
    DEFAULT_SEVERITY Info
)

configure_file(config-workspace.h.in config-workspace.h @ONLY)
add_executable(xembedsniproxy ${proxy_sources})
target_include_directories(xembedsniproxy PRIVATE "${proxy_dir}" "${CMAKE_CURRENT_BINARY_DIR}")
target_link_libraries(xembedsniproxy PRIVATE
    Qt6::Core Qt6::DBus Qt6::Gui
    KF6::CoreAddons KF6::Crash KF6::DBusAddons KF6::WindowSystem
    X11::Xtst
    XCB::XCB XCB::XFIXES XCB::DAMAGE XCB::COMPOSITE XCB::RANDR
    XCB::SHM XCB::UTIL XCB::IMAGE XCB::SHAPE
)

install(TARGETS xembedsniproxy RUNTIME DESTINATION lib/cdex)
