#!/usr/bin/env bash
# Deliberately minimal YAML reader for THIS connector's fixed config
# schema (config.example.yaml) only -- not a general-purpose YAML
# parser. A real parser would be one more moving part (a dependency or
# hundreds of lines of edge cases) for a config file that never has
# more than two levels of nesting. If you change the shape of
# config.example.yaml, update the accessors below to match.
#
# Requires only `awk`, which ships with macOS.

CONFIG_FILE="${MNEMO_CONNECTOR_CONFIG:-$HOME/Library/Application Support/MnemosyneumConnector/config.yaml}"

# config_scalar <section> <key>
# Prints the value of a "key: value" line directly under a top-level
# section, e.g. `config_scalar photos enabled`.
config_scalar() {
    local section="$1" key="$2"
    awk -v section="$section" -v key="$key" '
        $0 ~ "^" section ":" { in_section = 1; section_indent = -1; next }
        in_section && /^[^ ]/ { in_section = 0 }
        in_section {
            match($0, /^ +/)
            indent = RLENGTH
            if (section_indent == -1) section_indent = indent
            if (indent == section_indent && $0 ~ "^ *" key ":") {
                line = $0
                sub("^ *" key ": *", "", line)
                sub(/[ \t]+#.*/, "", line)
                gsub(/^"|"$/, "", line)
                print line
                exit
            }
        }
    ' "$CONFIG_FILE"
}

# config_nested_scalar <section> <subsection> <key>
# Prints a scalar nested one level deeper, e.g.
# `config_nested_scalar mnemosyneum ssh user`.
config_nested_scalar() {
    local section="$1" subsection="$2" key="$3"
    awk -v section="$section" -v subsection="$subsection" -v key="$key" '
        $0 ~ "^" section ":" { in_section = 1; next }
        in_section && /^[^ ]/ { in_section = 0 }
        in_section && $0 ~ "^  " subsection ":" { in_subsection = 1; next }
        in_section && in_subsection && $0 ~ "^  [^ ]" { in_subsection = 0 }
        in_section && in_subsection && $0 ~ "^ *" key ":" {
            line = $0
            sub("^ *" key ": *", "", line)
            sub(/[ \t]+#.*/, "", line)
            gsub(/^"|"$/, "", line)
            print line
            exit
        }
    ' "$CONFIG_FILE"
}

# config_list <section> <key>
# Prints one value per line for a "key:\n  - a\n  - b" list directly
# under a section, e.g. `config_list photos exclude_albums`.
config_list() {
    local section="$1" key="$2"
    awk -v section="$section" -v key="$key" '
        $0 ~ "^" section ":" { in_section = 1; next }
        in_section && /^[^ ]/ { in_section = 0 }
        in_section && $0 ~ "^ *" key ":" { in_list = 1; next }
        in_section && in_list && $0 ~ "^ *- " {
            line = $0
            sub(/^ *- */, "", line)
            gsub(/^"|"$/, "", line)
            print line
            next
        }
        in_section && in_list && $0 !~ "^ *- " { in_list = 0 }
    ' "$CONFIG_FILE"
}

# config_icloud_folders
# Prints "source<TAB>target" per line for icloud_drive.folders (the
# one list-of-objects shape in the whole schema, so it gets its own
# accessor rather than a generic one).
config_icloud_folders() {
    awk '
        $0 ~ "^icloud_drive:" { in_section = 1; next }
        in_section && /^[^ ]/ { in_section = 0 }
        in_section && $0 ~ "^ *folders:" { in_list = 1; next }
        in_section && in_list && $0 ~ "^ *- source:" {
            src = $0; sub(/^ *- source: */, "", src); gsub(/^"|"$/, "", src)
            getline
            tgt = $0; sub(/^ *target: */, "", tgt); gsub(/^"|"$/, "", tgt)
            print src "\t" tgt
            next
        }
        in_section && in_list && $0 !~ "^ *- " && $0 !~ "^ *target:" { in_list = 0 }
    ' "$CONFIG_FILE"
}

# config_bool <section> <key>
# Returns success (0) if the scalar is "true", failure otherwise --
# use as `if config_bool photos enabled; then ...`.
config_bool() {
    [ "$(config_scalar "$1" "$2")" = "true" ]
}
