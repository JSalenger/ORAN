# Shared compile options, applied to every ORAN target through oran::options.
add_library(oran_options INTERFACE)
add_library(oran::options ALIAS oran_options)

target_compile_options(oran_options INTERFACE
  -Wall -Wextra -Wpedantic -Wshadow -Wconversion -Wsign-conversion
  -Wnon-virtual-dtor -Wold-style-cast -Woverloaded-virtual)

if(ORAN_WARNINGS_AS_ERRORS)
  target_compile_options(oran_options INTERFACE -Werror)
endif()

if(ORAN_ENABLE_SANITIZERS)
  target_compile_options(oran_options INTERFACE
    -fsanitize=address,undefined -fno-omit-frame-pointer)
  target_link_options(oran_options INTERFACE -fsanitize=address,undefined)
endif()
