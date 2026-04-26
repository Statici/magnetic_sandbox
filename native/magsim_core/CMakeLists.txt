cmake_minimum_required(VERSION 3.22)

project(magsim_core LANGUAGES CXX)

option(MAGSIM_REQUIRE_BULLET "Fail configure if Bullet is not found" OFF)
option(MAGSIM_BULLET_DOUBLE_PRECISION "Compile against a Bullet build that uses double precision" ON)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

find_package(Bullet QUIET)
if(MAGSIM_REQUIRE_BULLET AND NOT Bullet_FOUND)
    message(FATAL_ERROR "Bullet was required but find_package(Bullet) failed.")
endif()

add_library(magsim_core SHARED
    src/magsim_core.cpp
)

target_include_directories(magsim_core
    PUBLIC
        ${CMAKE_CURRENT_SOURCE_DIR}/include
)

if(Bullet_FOUND)
    target_compile_definitions(magsim_core PRIVATE MAGSIM_HAS_BULLET=1)
    if(MAGSIM_BULLET_DOUBLE_PRECISION)
        target_compile_definitions(magsim_core PRIVATE BT_USE_DOUBLE_PRECISION=1)
    endif()
    target_include_directories(magsim_core PRIVATE ${BULLET_INCLUDE_DIRS})
    target_link_libraries(magsim_core PRIVATE ${BULLET_LIBRARIES})
else()
    target_compile_definitions(magsim_core PRIVATE MAGSIM_HAS_BULLET=0)
endif()

if(WIN32)
    target_compile_definitions(magsim_core PRIVATE MAGSIM_CORE_EXPORTS=1)
endif()
