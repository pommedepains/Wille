from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import textwrap
import unittest


REPO_ROOT = Path(__file__).parents[3]
INSTALLER = REPO_ROOT / "install.sh"


class InstallerLuaMigrationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tempdir = tempfile.TemporaryDirectory(prefix="wille-installer-test-")
        self.root = Path(self.tempdir.name)
        self.home = self.root / "home"
        self.config_home = self.root / "config"
        self.runtime_dir = self.root / "runtime"
        self.fake_bin = self.root / "bin"
        self.home.mkdir()
        self.config_home.mkdir()
        self.runtime_dir.mkdir(mode=0o700)
        self.fake_bin.mkdir()

        self.env = os.environ.copy()
        self.env["WILLE_SKIP_BLESH"] = "1"   # no network in tests
        self.env.update(
            {
                "HOME": str(self.home),
                "XDG_CONFIG_HOME": str(self.config_home),
                "XDG_RUNTIME_DIR": str(self.runtime_dir),
                "TMPDIR": str(self.root),
                "INSTALLER_UNDER_TEST": str(INSTALLER),
            }
        )

    def tearDown(self) -> None:
        self.tempdir.cleanup()

    def run_installer_shell(
        self,
        body: str,
        *,
        extra_env: dict[str, str] | None = None,
        drop_root_privileges: bool = False,
        stdin: str | None = None,
    ) -> subprocess.CompletedProcess[str]:
        env = self.env.copy()
        if extra_env:
            env.update(extra_env)
        script = 'source "$INSTALLER_UNDER_TEST"\n' + textwrap.dedent(body)
        identity: dict[str, object] = {}
        if drop_root_privileges and os.geteuid() == 0:
            # GitHub's Arch container runs as root, while the installer requires
            # a normal user. Let this preflight test exercise the next guard.
            self.root.chmod(0o755)
            installer_copy = self.root / "install.sh"
            shutil.copyfile(INSTALLER, installer_copy)
            installer_copy.chmod(0o644)
            env["INSTALLER_UNDER_TEST"] = str(installer_copy)
            identity = {"user": 65534, "group": 65534, "extra_groups": []}
        return subprocess.run(
            ["/usr/bin/bash", "-c", script],
            env=env,
            cwd=self.root,
            text=True,
            capture_output=True,
            check=False,
            input=stdin,
            **identity,
        )

    def write_executable(self, name: str, source: str) -> None:
        path = self.fake_bin / name
        path.write_text(textwrap.dedent(source).lstrip(), encoding="utf-8")
        path.chmod(0o755)

    def install_fake_hyprland_tools(self) -> Path:
        verify_log = self.root / "hyprland-verify.log"
        self.write_executable(
            "pacman",
            """
            #!/bin/sh
            if [ "$1" = "-Q" ] && [ "$2" = "hyprland" ]; then
                printf 'hyprland %s\n' "${FAKE_HYPRLAND_VERSION:-0.55.2-1}"
                exit 0
            fi
            exit 2
            """,
        )
        self.write_executable(
            "vercmp",
            """
            #!/bin/sh
            printf '%s\n' "${FAKE_VERCMP_RESULT:-0}"
            """,
        )
        self.write_executable(
            "Hyprland",
            """
            #!/usr/bin/env bash
            set -eu
            config=""
            while (( $# > 0 )); do
                if [[ "$1" == "--config" ]]; then
                    shift
                    config="$1"
                fi
                shift
            done
            [[ -n "$config" ]]
            config_dir=$(dirname -- "$config")
            user=$(tr '\n' ';' <"$config_dir/user.lua")
            options=$(tr '\n' ';' <"$config_dir/wille_options.lua")
            printf '%s|%s|%s\n' "$config" "$user" "$options" >>"$FAKE_VERIFY_LOG"
            echo "ERR ]: [Socket2::UnixImpl] Couldn't bind the Hyprland Socket 2. FAKE-SOCKET-NOISE" >&2
            if grep -q 'INVALID_OVERRIDE' "$config_dir/user.lua"; then
                echo "FAKE-PARSE-DETAIL user.lua:1: syntax error"
                exit 23
            fi
            """,
        )
        return verify_log

    def test_sourcing_is_side_effect_free_and_repo_url_is_overridable(self) -> None:
        candidate = self.root / "candidate-repository"
        git_log = self.root / "git.log"
        self.write_executable(
            "git",
            """
            #!/bin/sh
            printf '%s\n' "$@" >"$FAKE_GIT_LOG"
            """,
        )
        result = self.run_installer_shell(
            """
            declare -F main >/dev/null
            clone_repo
            """,
            extra_env={
                "PATH": f"{self.fake_bin}{os.pathsep}{self.env['PATH']}",
                "FAKE_GIT_LOG": str(git_log),
                "WILLE_REPO_URL": str(candidate),
                "WILLE_BRANCH": "lua-candidate",
            },
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        git_args = git_log.read_text(encoding="utf-8").splitlines()
        self.assertEqual(
            git_args[:-1],
            [
                "clone",
                "--depth=1",
                "--branch",
                "lua-candidate",
                str(candidate),
            ],
        )
        self.assertTrue(git_args[-1].startswith(str(self.root / "Wille-install-")))

    def test_lua_and_legacy_overrides_are_both_preserved(self) -> None:
        result = self.run_installer_shell("printf '%s\n' \"${PRESERVED_FILES[@]}\"")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            result.stdout.splitlines(),
            [
                "hypr/user.lua",
                "hypr/user.conf",
                "quickshell/settings/Settings.qml",
            ],
        )

    def test_active_legacy_config_without_user_lua_fails_closed(self) -> None:
        legacy = self.config_home / "hypr/user.conf"
        legacy.parent.mkdir(parents=True)
        legacy.write_text("monitor = DP-1, preferred, auto, 1\n", encoding="utf-8")

        result = self.run_installer_shell(
            """
            BACKUP_OLD=false
            inspect_legacy_user_config
            """
        )

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Migrate active hypr/user.conf overrides", result.stderr)
        self.assertEqual(
            legacy.read_text(encoding="utf-8"),
            "monitor = DP-1, preferred, auto, 1\n",
        )

    def test_active_legacy_config_with_user_lua_is_preserved_for_migration(self) -> None:
        hypr_dir = self.config_home / "hypr"
        hypr_dir.mkdir(parents=True)
        (hypr_dir / "user.conf").write_text(
            "bind = SUPER, B, exec, firefox\n", encoding="utf-8"
        )
        (hypr_dir / "user.lua").write_text("-- migrated\n", encoding="utf-8")

        result = self.run_installer_shell(
            """
            BACKUP_OLD=false
            inspect_legacy_user_config
            printf 'active=%s\n' "$LEGACY_USER_CONF_ACTIVE"
            """
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("active=true\n", result.stdout)
        self.assertEqual(
            (hypr_dir / "user.lua").read_text(encoding="utf-8"), "-- migrated\n"
        )
        self.assertEqual(
            (hypr_dir / "user.conf").read_text(encoding="utf-8"),
            "bind = SUPER, B, exec, firefox\n",
        )

    def test_options_are_atomic_reversible_and_do_not_modify_user_lua(self) -> None:
        result = self.run_installer_shell(
            """
            target="$CONFIG_HOME/hypr/wille_options.lua"
            user="$CONFIG_HOME/hypr/user.lua"
            mkdir -p "$CONFIG_HOME/hypr"
            printf '%s\n' 'user-sentinel' >"$user"
            VM_GL_TWEAKS=true
            BOOT_WALLPAPER_VM=true
            write_wille_options "$target" false
            grep -q 'vm_software_gl = true' "$target"
            grep -q 'boot_wallpaper = true' "$target"
            VM_GL_TWEAKS=false
            BOOT_WALLPAPER_VM=false
            write_wille_options "$target" false
            cat "$target"
            printf 'mode=%s\n' "$(stat -c '%a' "$target")"
            printf 'user=%s\n' "$(cat "$user")"
            shopt -s nullglob
            leftovers=("$CONFIG_HOME/hypr"/.wille_options.lua.*)
            printf 'temporary-files=%s\n' "${#leftovers[@]}"
            """
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("vm_software_gl = false,\n", result.stdout)
        self.assertIn("boot_wallpaper = false,\n", result.stdout)
        self.assertIn("mode=644\n", result.stdout)
        self.assertIn("user=user-sentinel\n", result.stdout)
        self.assertIn("temporary-files=0\n", result.stdout)

    def test_deploy_restores_lua_legacy_and_quickshell_user_files(self) -> None:
        result = self.run_installer_shell(
            """
            mkdir -p "$CLONE_DIR/config/hypr" "$CLONE_DIR/config/quickshell/settings"
            mkdir -p "$CONFIG_HOME/hypr" "$CONFIG_HOME/quickshell/settings"
            printf '%s\n' 'managed-config' >"$CLONE_DIR/config/hypr/hyprland.lua"
            printf '%s\n' 'bundled-user' >"$CLONE_DIR/config/hypr/user.lua"
            printf '%s\n' 'return {}' >"$CLONE_DIR/config/hypr/wille_options.lua"
            printf '%s\n' 'bundled-settings' >"$CLONE_DIR/config/quickshell/settings/Settings.qml"
            printf '%s\n' 'preserved-lua' >"$CONFIG_HOME/hypr/user.lua"
            printf '%s\n' 'preserved-legacy' >"$CONFIG_HOME/hypr/user.conf"
            printf '%s\n' 'preserved-settings' >"$CONFIG_HOME/quickshell/settings/Settings.qml"
            BACKUP_OLD=false
            deploy_configs
            printf 'lua=%s\n' "$(cat "$CONFIG_HOME/hypr/user.lua")"
            printf 'legacy=%s\n' "$(cat "$CONFIG_HOME/hypr/user.conf")"
            printf 'settings=%s\n' "$(cat "$CONFIG_HOME/quickshell/settings/Settings.qml")"
            printf 'managed=%s\n' "$(cat "$CONFIG_HOME/hypr/hyprland.lua")"
            """
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("lua=preserved-lua\n", result.stdout)
        self.assertIn("legacy=preserved-legacy\n", result.stdout)
        self.assertIn("settings=preserved-settings\n", result.stdout)
        self.assertIn("managed=managed-config\n", result.stdout)

    def test_install_lock_background_prefers_the_bundled_wille_asset(self) -> None:
        result = self.run_installer_shell(
            """
            mkdir -p "$CLONE_DIR/assets/wallpapers" "$CONFIG_HOME/hypr"
            printf '%s\n' 'bundled-wille-lock' >"$CLONE_DIR/assets/wallpapers/Wille1.png"
            install_lock_background
            printf 'mode=%s\n' "$(stat -c '%a' "$CONFIG_HOME/hypr/lockbg.png")"
            """
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Installed Hyprlock background", result.stdout)
        self.assertIn("mode=644\n", result.stdout)
        self.assertEqual(
            (self.config_home / "hypr/lockbg.png").read_bytes(),
            b"bundled-wille-lock\n",
        )

    def test_bundled_font_assets_are_installed_per_user(self) -> None:
        data_home = self.root / "data"
        cache_log = self.root / "font-cache.log"
        self.write_executable(
            "fc-cache",
            """
            #!/bin/sh
            printf '%s\n' "$@" >"$FAKE_FONT_CACHE_LOG"
            """,
        )

        result = self.run_installer_shell(
            """
            source_dir="$CLONE_DIR/assets/fonts/share-tech-mono"
            mkdir -p "$source_dir"
            printf '%s\n' 'font-bytes' >"$source_dir/ShareTechMono-Regular.ttf"
            printf '%s\n' 'license-text' >"$source_dir/OFL.txt"
            plex_source="$CLONE_DIR/config/quickshell/assets/fonts/ibm-plex-mono"
            mkdir -p "$plex_source"
            for asset in IBMPlexMono-Regular.ttf IBMPlexMono-Medium.ttf OFL.txt; do
                printf '%s\n' "$asset" >"$plex_source/$asset"
            done
            install_font_assets
            font_dir="$XDG_DATA_HOME/fonts/Wille"
            stat -c 'font-mode=%a' "$font_dir/ShareTechMono-Regular.ttf"
            stat -c 'license-mode=%a' "$font_dir/OFL.txt"
            shopt -s nullglob
            leftovers=("$font_dir"/.*.??????)
            printf 'temporary-files=%s\n' "${#leftovers[@]}"
            """,
            extra_env={
                "XDG_DATA_HOME": str(data_home),
                "PATH": f"{self.fake_bin}{os.pathsep}{self.env['PATH']}",
                "FAKE_FONT_CACHE_LOG": str(cache_log),
            },
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        font_dir = data_home / "fonts/Wille"
        self.assertEqual(
            (font_dir / "ShareTechMono-Regular.ttf").read_bytes(), b"font-bytes\n"
        )
        self.assertEqual((font_dir / "OFL.txt").read_bytes(), b"license-text\n")
        for asset in ("IBMPlexMono-Regular.ttf", "IBMPlexMono-Medium.ttf", "OFL.txt"):
            installed = font_dir / "ibm-plex-mono" / asset
            self.assertEqual(installed.read_text(), asset + "\n")
            self.assertEqual(installed.stat().st_mode & 0o777, 0o644)
        self.assertFalse(list((font_dir / "ibm-plex-mono").glob(".*")))
        self.assertIn("font-mode=644\n", result.stdout)
        self.assertIn("license-mode=644\n", result.stdout)
        self.assertIn("temporary-files=0\n", result.stdout)
        self.assertIn(str(font_dir), cache_log.read_text(encoding="utf-8"))

    def test_missing_bundled_font_leaves_installed_fonts_unchanged(self) -> None:
        data_home = self.root / "data"
        result = self.run_installer_shell(
            """
            source_dir="$CLONE_DIR/assets/fonts/share-tech-mono"
            mkdir -p "$source_dir"
            printf '%s\\n' 'new-font' >"$source_dir/ShareTechMono-Regular.ttf"
            printf '%s\\n' 'license' >"$source_dir/OFL.txt"
            plex_source="$CLONE_DIR/config/quickshell/assets/fonts/ibm-plex-mono"
            mkdir -p "$plex_source"
            printf '%s\\n' 'new-plex-font' >"$plex_source/IBMPlexMono-Regular.ttf"
            printf '%s\\n' 'license' >"$plex_source/OFL.txt"
            font_dir="$XDG_DATA_HOME/fonts/Wille"
            mkdir -p "$font_dir"
            printf '%s\\n' 'keep-installed-font' >"$font_dir/ShareTechMono-Regular.ttf"
            install_font_assets
            """,
            extra_env={"XDG_DATA_HOME": str(data_home)},
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Bundled IBM Plex Mono asset is missing or empty: IBMPlexMono-Medium.ttf",
                      result.stderr)
        font_dir = data_home / "fonts/Wille"
        self.assertEqual((font_dir / "ShareTechMono-Regular.ttf").read_bytes(),
                         b"keep-installed-font\n")
        self.assertEqual([p.name for p in font_dir.iterdir()], ["ShareTechMono-Regular.ttf"])

    def test_deploy_preserves_exact_relative_symlinks_for_all_user_files(self) -> None:
        custom_dir = self.config_home / "custom"
        custom_dir.mkdir()
        targets = {
            "hypr/user.lua": ("../custom/user.lua", "preserved-lua\n"),
            "hypr/user.conf": ("../custom/user.conf", "preserved-legacy\n"),
            "quickshell/settings/Settings.qml": (
                "../../custom/Settings.qml",
                "preserved-settings\n",
            ),
        }
        for _, (link_text, contents) in targets.items():
            target = (custom_dir / Path(link_text).name)
            target.write_text(contents, encoding="utf-8")

        hypr_dir = self.config_home / "hypr"
        settings_dir = self.config_home / "quickshell/settings"
        hypr_dir.mkdir()
        settings_dir.mkdir(parents=True)
        for rel, (link_text, _) in targets.items():
            (self.config_home / rel).symlink_to(link_text)

        result = self.run_installer_shell(
            """
            mkdir -p "$CLONE_DIR/config/hypr" "$CLONE_DIR/config/quickshell/settings"
            printf '%s\n' 'managed-config' >"$CLONE_DIR/config/hypr/hyprland.lua"
            printf '%s\n' 'bundled-user' >"$CLONE_DIR/config/hypr/user.lua"
            printf '%s\n' 'return {}' >"$CLONE_DIR/config/hypr/wille_options.lua"
            printf '%s\n' 'bundled-settings' >"$CLONE_DIR/config/quickshell/settings/Settings.qml"
            BACKUP_OLD=false
            deploy_configs
            """
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        for rel, (link_text, contents) in targets.items():
            with self.subTest(rel=rel):
                restored = self.config_home / rel
                self.assertTrue(restored.is_symlink())
                self.assertEqual(os.readlink(restored), link_text)
                self.assertEqual(restored.read_text(encoding="utf-8"), contents)

    def test_external_target_shared_with_managed_alias_survives(self) -> None:
        external_kitty = self.root / "external-kitty"
        external_kitty.mkdir()
        target = external_kitty / "user.lua"
        target.write_text("external-user\n", encoding="utf-8")

        hypr_dir = self.config_home / "hypr"
        hypr_dir.mkdir()
        preserved = hypr_dir / "user.lua"
        preserved.symlink_to(target)
        kitty_alias = self.config_home / "kitty"
        kitty_alias.symlink_to("../external-kitty", target_is_directory=True)

        result = self.run_installer_shell(
            """
            mkdir -p "$CLONE_DIR/config/hypr" "$CLONE_DIR/config/kitty"
            printf '%s\n' 'managed-config' >"$CLONE_DIR/config/hypr/hyprland.lua"
            printf '%s\n' 'bundled-user' >"$CLONE_DIR/config/hypr/user.lua"
            printf '%s\n' 'return {}' >"$CLONE_DIR/config/hypr/wille_options.lua"
            printf '%s\n' 'managed-kitty' >"$CLONE_DIR/config/kitty/kitty.conf"
            BACKUP_OLD=false
            deploy_configs
            """
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(preserved.is_symlink())
        self.assertEqual(os.readlink(preserved), str(target))
        self.assertEqual(preserved.read_text(encoding="utf-8"), "external-user\n")
        self.assertEqual(target.read_text(encoding="utf-8"), "external-user\n")
        self.assertFalse(kitty_alias.is_symlink())
        self.assertEqual(
            (kitty_alias / "kitty.conf").read_text(encoding="utf-8"),
            "managed-kitty\n",
        )

    def test_path_is_within_requires_a_path_component_boundary(self) -> None:
        result = self.run_installer_shell(
            """
            root="$CONFIG_HOME/hypr"
            path_is_within "$root" "$root"
            path_is_within "$root/user.lua" "$root"
            ! path_is_within "$CONFIG_HOME/hypr-old/user.lua" "$root"
            path_is_within "/" "/"
            path_is_within "/etc/file" "/"
            """
        )

        self.assertEqual(result.returncode, 0, result.stderr)

    def test_managed_path_symlink_dependencies_fail_before_deployment(self) -> None:
        cases = (
            (
                "same-managed-directory",
                "hypr/user.lua",
                "local-user.lua",
                "direct",
            ),
            (
                "cross-managed-directory",
                "hypr/user.conf",
                "../quickshell/local-user.conf",
                "direct",
            ),
            (
                "managed-intermediate-link",
                "quickshell/settings/Settings.qml",
                "../settings-source.qml",
                "intermediate",
            ),
            (
                "outside-alias-into-managed-directory",
                "hypr/user.lua",
                "../outside-alias/aliased-user.lua",
                "outside-alias",
            ),
            (
                "outside-through-managed-link-to-external-target",
                "hypr/user.lua",
                "../outside-chain/user.lua",
                "outside-managed-outside",
            ),
            (
                "managed-root-alias-changes-relative-link-anchor",
                "hypr/user.lua",
                "../external-user.lua",
                "managed-root-alias",
            ),
        )

        for name, preserved_rel, link_text, setup_kind in cases:
            with self.subTest(case=name):
                case_root = self.root / name
                config_home = case_root / "config"
                hypr_dir = config_home / "hypr"
                settings_dir = config_home / "quickshell/settings"
                if setup_kind == "managed-root-alias":
                    external_hypr = case_root / "external-hypr"
                    external_hypr.mkdir(parents=True)
                    config_home.mkdir()
                    hypr_dir.symlink_to("../external-hypr", target_is_directory=True)
                else:
                    hypr_dir.mkdir(parents=True)
                settings_dir.mkdir(parents=True)

                sentinel = hypr_dir / "managed-sentinel"
                sentinel.write_bytes(b"original-managed-state\n")
                if setup_kind == "intermediate":
                    target = config_home / "external/Settings.qml"
                    target.parent.mkdir()
                    intermediate = config_home / "quickshell/settings-source.qml"
                    intermediate.symlink_to("../external/Settings.qml")
                elif setup_kind == "outside-alias":
                    target = hypr_dir / "aliased-user.lua"
                    alias = config_home / "outside-alias"
                    alias.symlink_to("hypr", target_is_directory=True)
                elif setup_kind == "outside-managed-outside":
                    target = case_root / "external/user.lua"
                    target.parent.mkdir()
                    managed_bridge = hypr_dir / "bridge"
                    managed_bridge.symlink_to(
                        "../../external", target_is_directory=True
                    )
                    alias = config_home / "outside-chain"
                    alias.symlink_to("hypr/bridge", target_is_directory=True)
                elif setup_kind == "managed-root-alias":
                    target = case_root / "external-user.lua"
                else:
                    target = (config_home / preserved_rel).parent / link_text
                    target = target.resolve(strict=False)

                target.write_bytes(f"target-for-{name}\n".encode())
                preserved = config_home / preserved_rel
                preserved.parent.mkdir(parents=True, exist_ok=True)
                preserved.symlink_to(link_text)

                original_sentinel = sentinel.read_bytes()
                original_target = target.read_bytes()
                original_link_text = os.readlink(preserved)
                result = self.run_installer_shell(
                    """
                    mkdir -p "$CLONE_DIR/config/hypr" "$CLONE_DIR/config/quickshell/settings"
                    printf '%s\n' 'replacement-config' >"$CLONE_DIR/config/hypr/hyprland.lua"
                    printf '%s\n' 'bundled-user' >"$CLONE_DIR/config/hypr/user.lua"
                    printf '%s\n' 'return {}' >"$CLONE_DIR/config/hypr/wille_options.lua"
                    printf '%s\n' 'bundled-settings' >"$CLONE_DIR/config/quickshell/settings/Settings.qml"
                    BACKUP_OLD=false
                    deploy_configs
                    """,
                    extra_env={"XDG_CONFIG_HOME": str(config_home)},
                )

                self.assertNotEqual(result.returncode, 0)
                self.assertIn(str(preserved), result.stderr)
                self.assertIn(link_text, result.stderr)
                self.assertIn("deployment would remove", result.stderr)
                self.assertIn("Move the target outside", result.stderr)
                self.assertEqual(sentinel.read_bytes(), original_sentinel)
                self.assertTrue(preserved.is_symlink())
                self.assertEqual(os.readlink(preserved), original_link_text)
                self.assertEqual(target.read_bytes(), original_target)
                if setup_kind == "intermediate":
                    self.assertTrue(intermediate.is_symlink())
                    self.assertEqual(
                        os.readlink(intermediate), "../external/Settings.qml"
                    )
                elif setup_kind == "outside-alias":
                    self.assertTrue(alias.is_symlink())
                    self.assertEqual(os.readlink(alias), "hypr")
                elif setup_kind == "outside-managed-outside":
                    self.assertTrue(alias.is_symlink())
                    self.assertEqual(os.readlink(alias), "hypr/bridge")
                    self.assertTrue(managed_bridge.is_symlink())
                    self.assertEqual(os.readlink(managed_bridge), "../../external")
                elif setup_kind == "managed-root-alias":
                    self.assertTrue(hypr_dir.is_symlink())
                    self.assertEqual(os.readlink(hypr_dir), "../external-hypr")
                if preserved_rel != "hypr/user.lua":
                    user_lua = hypr_dir / "user.lua"
                    self.assertFalse(user_lua.exists())
                    self.assertFalse(user_lua.is_symlink())

    def assert_unsafe_preserved_symlink_fails_before_replacement(
        self, link_text: str
    ) -> subprocess.CompletedProcess[str]:
        hypr_dir = self.config_home / "hypr"
        hypr_dir.mkdir(parents=True)
        managed = hypr_dir / "hyprland.lua"
        managed.write_text("original-config\n", encoding="utf-8")
        (hypr_dir / "user.lua").symlink_to(link_text)

        result = self.run_installer_shell(
            """
            mkdir -p "$CLONE_DIR/config/hypr"
            printf '%s\n' 'replacement-config' >"$CLONE_DIR/config/hypr/hyprland.lua"
            printf '%s\n' 'bundled-user' >"$CLONE_DIR/config/hypr/user.lua"
            printf '%s\n' 'return {}' >"$CLONE_DIR/config/hypr/wille_options.lua"
            BACKUP_OLD=false
            deploy_configs
            """
        )

        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(managed.read_text(encoding="utf-8"), "original-config\n")
        self.assertTrue((hypr_dir / "user.lua").is_symlink())
        self.assertEqual(os.readlink(hypr_dir / "user.lua"), link_text)
        return result

    def test_dangling_preserved_symlink_fails_before_config_replacement(self) -> None:
        result = self.assert_unsafe_preserved_symlink_fails_before_replacement(
            "../missing-user.lua"
        )

        self.assertIn("dangling symlink", result.stderr)

    def test_preserved_symlink_to_directory_fails_before_config_replacement(self) -> None:
        directory_target = self.config_home / "custom-directory"
        directory_target.mkdir()
        result = self.assert_unsafe_preserved_symlink_fails_before_replacement(
            "../custom-directory"
        )

        self.assertIn("does not resolve to a regular file", result.stderr)

    def test_preflight_rejects_incompatible_realpath_before_sudo(self) -> None:
        sudo_log_dir = self.root / "sudo-log"
        sudo_log_dir.mkdir()
        sudo_log_dir.chmod(0o777)
        sudo_log = sudo_log_dir / "calls"
        self.write_executable("pacman", "#!/bin/sh\nexit 0\n")
        self.write_executable("curl", "#!/bin/sh\nexit 0\n")
        self.write_executable(
            "sudo",
            """
            #!/bin/sh
            printf 'called\n' >"$FAKE_SUDO_LOG"
            exit 99
            """,
        )
        self.write_executable("realpath", "#!/bin/sh\nexit 64\n")

        result = self.run_installer_shell(
            f'PATH="{self.fake_bin}"\npreflight\n',
            extra_env={"FAKE_SUDO_LOG": str(sudo_log)},
            drop_root_privileges=True,
        )

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("GNU realpath with --canonicalize-missing", result.stderr)
        self.assertFalse(sudo_log.exists())

    def run_fake_validation(
        self,
        user_source: str,
        *,
        relative_symlink: bool = False,
        extra_env: dict[str, str] | None = None,
    ) -> tuple[subprocess.CompletedProcess[str], list[str]]:
        verify_log = self.install_fake_hyprland_tools()
        (self.config_home / "hypr").mkdir(parents=True, exist_ok=True)
        user_lua = self.config_home / "hypr/user.lua"
        if relative_symlink:
            target = self.config_home / "external-user.lua"
            target.write_text(user_source, encoding="utf-8")
            user_lua.symlink_to("../external-user.lua")
        else:
            user_lua.write_text(user_source, encoding="utf-8")
        env = {
            "PATH": f"{self.fake_bin}{os.pathsep}{self.env['PATH']}",
            "FAKE_VERIFY_LOG": str(verify_log),
        }
        if extra_env:
            env.update(extra_env)
        result = self.run_installer_shell(
            """
            mkdir -p "$CLONE_DIR/config/hypr"
            printf '%s\n' 'bundled-config' >"$CLONE_DIR/config/hypr/hyprland.lua"
            printf '%s\n' 'bundled-user' >"$CLONE_DIR/config/hypr/user.lua"
            VM_GL_TWEAKS=true
            BOOT_WALLPAPER_VM=true
            write_wille_options "$CLONE_DIR/config/hypr/wille_options.lua" false
            validate_hyprland_config
            """,
            extra_env=env,
        )
        lines = verify_log.read_text(encoding="utf-8").splitlines() if verify_log.exists() else []
        return result, lines

    def test_hyprland_validates_bundled_then_effective_candidate(self) -> None:
        result, lines = self.run_fake_validation("preserved-user\n")

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("FAKE-SOCKET-NOISE", result.stdout + result.stderr)   # a good check is quiet
        self.assertEqual(len(lines), 2)
        self.assertIn("bundled-user;", lines[0])
        self.assertIn("preserved-user;", lines[1])
        for line in lines:
            self.assertIn("vm_software_gl = true", line)
            self.assertIn("boot_wallpaper = true", line)

    def test_invalid_preserved_user_lua_fails_candidate_validation(self) -> None:
        result, lines = self.run_fake_validation("INVALID_OVERRIDE\n")

        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(len(lines), 2)
        self.assertIn("candidate Lua configuration", result.stderr)
        self.assertIn("FAKE-PARSE-DETAIL", result.stderr)                        # a failed one says why

    def test_relative_user_lua_symlink_is_dereferenced_only_for_validation(self) -> None:
        result, lines = self.run_fake_validation(
            "relative-symlink-user\n", relative_symlink=True
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(lines), 2)
        self.assertIn("relative-symlink-user;", lines[1])
        user_lua = self.config_home / "hypr/user.lua"
        self.assertTrue(user_lua.is_symlink())
        self.assertEqual(os.readlink(user_lua), "../external-user.lua")

    def test_hyprland_below_native_lua_floor_is_rejected(self) -> None:
        result, lines = self.run_fake_validation(
            "preserved-user\n",
            extra_env={
                "FAKE_HYPRLAND_VERSION": "0.54.0-1",
                "FAKE_VERCMP_RESULT": "-1",
            },
        )

        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(lines, [])
        self.assertIn("0.55.2 or newer", result.stderr)

    def test_main_prepares_options_before_validation_and_deployment(self) -> None:
        source = INSTALLER.read_text(encoding="utf-8")
        main_body = source.split("main() {", 1)[1].split("\n}", 1)[0]

        render = main_body.index('write_wille_options "$CLONE_DIR/config/hypr/wille_options.lua"')
        validate_font = main_body.index("validate_font_assets")
        install_font = main_body.index("install_font_assets")
        validate = main_body.index("validate_hyprland_config")
        deploy = main_body.index("deploy_configs")
        finalize = main_body.index("finalize")
        self.assertLess(validate_font, deploy)
        self.assertLess(deploy, install_font)
        self.assertLess(install_font, finalize)
        self.assertLess(render, validate)
        self.assertLess(validate, deploy)
        self.assertNotIn("INSTALL_AUR", source)
        self.assertNotIn("bootstrap_aur_helper", source)
        self.assertNotIn("base-devel", source)
        self.assertNotIn("apply_vm_software_gl_tweaks_deployed", source)
        self.assertNotIn("exec-once = sleep 4 && awww img", source)
        self.assertNotIn("hyprland.conf", source)

    def test_legacy_data_is_moved_and_never_overwritten(self) -> None:
        data_home = self.root / "data"
        (data_home / "tsugumori" / "clipboard").mkdir(parents=True)
        (data_home / "tsugumori" / "notes.json").write_text("notes", encoding="utf-8")
        (data_home / "tsugumori" / "clipboard" / "entry").write_text("clip", encoding="utf-8")

        result = self.run_installer_shell(
            "migrate_legacy_data",
            extra_env={"XDG_DATA_HOME": str(data_home)},
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse((data_home / "tsugumori").exists())
        self.assertEqual((data_home / "wille" / "notes.json").read_text(encoding="utf-8"), "notes")
        self.assertEqual((data_home / "wille" / "clipboard" / "entry").read_text(encoding="utf-8"), "clip")

        # A second run, or an existing destination, must leave both sides alone.
        (data_home / "tsugumori").mkdir()
        (data_home / "tsugumori" / "kept.txt").write_text("old", encoding="utf-8")
        result = self.run_installer_shell(
            "migrate_legacy_data",
            extra_env={"XDG_DATA_HOME": str(data_home)},
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((data_home / "tsugumori" / "kept.txt").read_text(encoding="utf-8"), "old")
        self.assertEqual((data_home / "wille" / "notes.json").read_text(encoding="utf-8"), "notes")

    def test_legacy_settings_accent_is_updated_only_when_it_is_the_old_default(self) -> None:
        settings = self.config_home / "quickshell/settings/Settings.qml"
        settings.parent.mkdir(parents=True)
        settings.write_text('curtainColor: "#cc1515"  // old\n', encoding="utf-8")
        result = self.run_installer_shell("migrate_legacy_user_files")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('curtainColor: "#1ec8f0"', settings.read_text(encoding="utf-8"))

        settings.write_text('curtainColor: "#00ff88"  // custom\n', encoding="utf-8")
        result = self.run_installer_shell("migrate_legacy_user_files")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('curtainColor: "#00ff88"', settings.read_text(encoding="utf-8"))

    def test_legacy_user_files_that_mention_the_old_name_are_reported_not_rewritten(self) -> None:
        user_lua = self.config_home / "hypr/user.lua"
        user_lua.parent.mkdir(parents=True)
        original = 'hl.bind("SUPER + P", hl.dsp.exec_cmd("qs ipc call tsugumoriShell togglePlayer"))\n'
        user_lua.write_text(original, encoding="utf-8")
        result = self.run_installer_shell("migrate_legacy_user_files")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("willeShell", result.stdout)
        self.assertEqual(user_lua.read_text(encoding="utf-8"), original)

    def test_legacy_nautilus_font_and_cache_artifacts_are_removed_with_backup(self) -> None:
        data_home = self.root / "data"
        legacy_files = {
            self.config_home / "nautilus/tsugumori/style.css": "css",
            data_home / "nautilus-python/extensions/tsugumori.py": "ext",
            self.config_home / "environment.d/80-tsugumori-filechooser.conf": "GTK3_MODULES=old",
            data_home / "fonts/Tsugumori/ShareTechMono-Regular.ttf": "font",
            self.home / ".cache/tsugumori/runtime/x": "cache",
            self.runtime_dir / "tsugumori/lock": "runtime",
        }
        for path, text in legacy_files.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
        unrelated = self.config_home / "nautilus/other/keep.css"
        unrelated.parent.mkdir(parents=True)
        unrelated.write_text("keep", encoding="utf-8")
        gtk_css = self.config_home / "gtk-4.0/gtk.css"
        gtk_css.parent.mkdir(parents=True)
        gtk_css.write_text(
            '@import url("../nautilus/tsugumori/filechooser-gtk4.css");\n'
            '@import url("../nautilus/wille/filechooser-gtk4.css");\n'
            "window { color: red; }\n",
            encoding="utf-8",
        )

        result = self.run_installer_shell(
            """
            BACKUP_OLD=true
            INSTALL_NAUTILUS=true
            cleanup_legacy_install
            printf '%s' "$BACKUP_DIR" >"$HOME/backup-dir"
            """,
            extra_env={"XDG_DATA_HOME": str(data_home)},
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        backup = Path((self.home / "backup-dir").read_text(encoding="utf-8"))
        for path in legacy_files:
            self.assertFalse(path.exists(), str(path))
        self.assertEqual(unrelated.read_text(encoding="utf-8"), "keep")
        self.assertEqual(
            gtk_css.read_text(encoding="utf-8"),
            '@import url("../nautilus/wille/filechooser-gtk4.css");\nwindow { color: red; }\n',
        )
        self.assertEqual((backup / "config/nautilus/tsugumori/style.css").read_text(encoding="utf-8"), "css")
        self.assertEqual((backup / "data/fonts/Tsugumori/ShareTechMono-Regular.ttf").read_text(encoding="utf-8"), "font")
        self.assertIn("tsugumori", (backup / "config/gtk-4.0/gtk.css").read_text(encoding="utf-8"))

    def test_legacy_nautilus_artifacts_are_kept_when_nautilus_is_not_installed(self) -> None:
        old_theme = self.config_home / "nautilus/tsugumori/style.css"
        old_theme.parent.mkdir(parents=True)
        old_theme.write_text("css", encoding="utf-8")
        result = self.run_installer_shell(
            """
            BACKUP_OLD=false
            INSTALL_NAUTILUS=false
            cleanup_legacy_install
            """,
            extra_env={"XDG_DATA_HOME": str(self.root / "data")},
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(old_theme.exists())

    def test_local_checkout_is_installed_from_disk_including_uncommitted_files(self) -> None:
        source = self.root / "checkout"
        (source / "config/hypr").mkdir(parents=True)
        (source / "packages").mkdir()
        (source / ".git").mkdir()
        (source / ".git/HEAD").write_text("ref: refs/heads/master\n", encoding="utf-8")
        (source / "config/hypr/hyprland.lua").write_text("-- edited, not committed\n", encoding="utf-8")
        shutil.copyfile(INSTALLER, source / "install.sh")

        script = (
            f'source "{source}/install.sh"\n'
            'clone_repo >/dev/null\n'
            'printf "%s|" "$LOCAL_SOURCE"\n'
            'cat "$CLONE_DIR/config/hypr/hyprland.lua"\n'
            '[[ ! -e "$CLONE_DIR/.git" ]] && echo no-git\n'
            'rm -rf "$CLONE_DIR"\n'
        )
        env = self.env.copy()
        env["TMPDIR"] = str(self.root)
        result = subprocess.run(["/usr/bin/bash", "-c", script], env=env, cwd=self.root,
                                text=True, capture_output=True, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(f"{source}|-- edited, not committed", result.stdout)
        self.assertIn("no-git", result.stdout)

    def test_explicit_repo_url_overrides_the_local_checkout(self) -> None:
        result = self.run_installer_shell(
            'printf "%s|%s" "$REPO_URL" "$LOCAL_SOURCE"',
            extra_env={"WILLE_REPO_URL": "https://example.invalid/Wille.git"},
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "https://example.invalid/Wille.git|")

    def test_connectivity_check_accepts_any_http_answer_and_tries_every_host(self) -> None:
        # A site answering 403 to curl still proves the network works; curl
        # without -f exits 0 then. The first two hosts fail at transport level.
        self.write_executable(
            "curl",
            "#!/bin/sh\n"
            'case "$*" in\n'
            '  *archlinux.org*|*pkgbuild.com*) exit 28 ;;\n'
            "  *) exit 0 ;;\n"
            "esac\n",
        )
        path_env = {"PATH": f"{self.fake_bin}{os.pathsep}{self.env['PATH']}"}
        result = self.run_installer_shell(self.connectivity_snippet(), extra_env=path_env)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

        self.write_executable("curl", "#!/bin/sh\nexit 28\n")
        result = self.run_installer_shell(self.connectivity_snippet(), extra_env=path_env)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("No internet", result.stdout + result.stderr)

    @staticmethod
    def connectivity_snippet() -> str:
        # Extract just the connectivity block so sudo and realpath are not needed.
        text = INSTALLER.read_text(encoding="utf-8")
        start = text.index("    # Any HTTP answer proves the connection works")
        end = text.index("    if [[ -n \"${HYPRLAND_INSTANCE_SIGNATURE")
        return "check_net() {\n" + text[start:end] + "}\ncheck_net\n"

    def sddm_env(self) -> dict[str, str]:
        self.write_executable("sudo", '#!/bin/sh\nexec "$@"\n')
        return {
            "PATH": f"{self.fake_bin}{os.pathsep}{self.env['PATH']}",
            "WILLE_SDDM_THEMES_DIR": str(self.root / "sddm/themes"),
            "WILLE_SDDM_CONF_DIR": str(self.root / "sddm/conf.d"),
            "WILLE_SDDM_MAIN_CONF": str(self.root / "sddm/sddm.conf"),
            "TMPDIR": str(self.root),
        }

    def fake_systemctl(self, *, default: str, enabled: tuple[str, ...]) -> Path:
        log = self.root / "systemctl.log"
        names = " ".join(f"{name}.service" for name in enabled)
        self.write_executable(
            "systemctl",
            f"""#!/bin/sh
echo "$*" >> "{log}"
case "$1" in
    get-default) echo {default} ;;
    is-enabled) for n in {names}; do [ "$2" = "$n" ] && {{ echo enabled; exit 0; }}; done; echo disabled; exit 1 ;;
esac
exit 0
""",
        )
        return log

    def seed_run(self, keymap: str, *, sddm: bool) -> subprocess.CompletedProcess[str]:
        helper_dir = self.config_home / "quickshell"
        helper_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy(REPO_ROOT / "config/quickshell/wille-keyboard.sh", helper_dir / "wille-keyboard.sh")
        (self.root / "vconsole.conf").write_text(keymap, encoding="utf-8")
        self.write_executable("localectl", f'#!/bin/sh\necho "$*" >> "{self.root}/localectl.log"\n')
        env = {
            "PATH": f"{self.fake_bin}{os.pathsep}{self.env['PATH']}",
            "WILLE_VCONSOLE_CONF": str(self.root / "vconsole.conf"),
            "WILLE_KEYBOARD_SYNC": "1",
            "XDG_STATE_HOME": str(self.root / "state"),
        }
        return self.run_installer_shell(
            f"INSTALL_SDDM_THEME={'true' if sddm else 'false'}\nseed_keyboard_layout", extra_env=env)

    def test_the_console_keymap_answers_the_keyboard_question(self) -> None:
        result = self.seed_run("KEYMAP=fr\n", sddm=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("AZERTY", result.stdout)
        self.assertEqual((self.root / "state/wille/keyboard-layout").read_text(encoding="utf-8"), "fr\n")
        self.assertEqual((self.root / "localectl.log").read_text(encoding="utf-8").strip(), "set-x11-keymap fr")

    def test_an_unknown_console_keymap_leaves_the_question_for_later(self) -> None:
        result = self.seed_run("KEYMAP=be-latin1\n", sddm=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("will ask once", result.stdout)
        self.assertFalse((self.root / "state/wille/keyboard-layout").exists())

    def test_without_sddm_the_system_layout_is_not_touched(self) -> None:
        result = self.seed_run("KEYMAP=us\n", sddm=False)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual((self.root / "state/wille/keyboard-layout").read_text(encoding="utf-8"), "us\n")
        self.assertFalse((self.root / "localectl.log").exists())

    def rollback_env(self) -> dict[str, str]:
        env = self.sddm_env()
        env["XDG_STATE_HOME"] = str(self.root / "state")
        env["WILLE_GETTY_DROPIN_DIR"] = str(self.root / "systemd")
        env["WILLE_ALLOW_ROOT"] = "1"
        return env

    ROLLBACK_SETUP = """
        mkdir -p "$CONFIG_HOME/hypr" "$CONFIG_HOME/waybar" "$BACKUP_DIR/hypr"
        echo old > "$BACKUP_DIR/hypr/old.txt"
        echo new > "$CONFIG_HOME/hypr/new.txt"
        printf 'export X=1\\nexec Hyprland\\n' > "$BACKUP_DIR/login-profile.bash_profile"
        printf 'export X=1\\n: # Disabled by Wille: exec Hyprland\\n' > "$HOME/.bash_profile"
        mkdir -p "$WILLE_SDDM_THEMES_DIR/wille" "$WILLE_SDDM_CONF_DIR"
        echo x > "$WILLE_SDDM_CONF_DIR/10-wille.conf"
        BACKUP_OLD=true
        REC_BACKED_UP=(hypr); REC_FRESH=(waybar)
        REC_PREV_TARGET=multi-user.target; REC_SDDM_WAS_ENABLED=no
        REC_DISABLED_DMS=(gdm); REC_SDDM_THEME=yes
        REC_PROFILES=("$HOME/.bash_profile|login-profile.bash_profile")
        write_install_record
    """

    def test_rollback_puts_everything_back_and_deletes_nothing(self) -> None:
        env = self.rollback_env()
        log = self.fake_systemctl(default="graphical.target", enabled=())
        result = self.run_installer_shell(
            self.ROLLBACK_SETUP + "\nASSUME_YES=true\nrollback_install\n", extra_env=env)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        cfg = self.config_home
        self.assertEqual((cfg / "hypr/old.txt").read_text(encoding="utf-8"), "old\n")
        self.assertFalse((cfg / "hypr/new.txt").exists())
        aside = [p for p in cfg.iterdir() if ".wille-rolled-back-" in p.name]
        self.assertEqual(sorted(p.name.split(".wille")[0] for p in aside), ["hypr", "waybar"])
        self.assertTrue(any((p / "new.txt").exists() for p in aside))
        self.assertFalse((cfg / "waybar").exists())
        self.assertIn("exec Hyprland", (self.home / ".bash_profile").read_text(encoding="utf-8"))
        self.assertFalse((self.root / "sddm/themes/wille").exists())
        self.assertFalse((self.root / "sddm/conf.d/10-wille.conf").exists())
        calls = log.read_text(encoding="utf-8").splitlines()
        self.assertIn("set-default multi-user.target", calls)
        self.assertIn("disable sddm.service", calls)
        self.assertIn("enable --force gdm.service", calls)
        state = self.root / "state/wille"
        self.assertFalse((state / "last-install").exists())
        self.assertEqual(len(list(state.glob("last-install.rolled-back-*"))), 1)

    def test_rollback_puts_the_nvidia_setting_aside_and_keeps_the_packages(self) -> None:
        env = self.rollback_env()
        self.fake_systemctl(default="graphical.target", enabled=())
        conf = self.root / "modprobe" / "wille-nvidia.conf"
        setup = self.ROLLBACK_SETUP.replace("write_install_record",
            f'mkdir -p "{conf.parent}"; echo "options nvidia_drm modeset=1" > "{conf}"; REC_NVIDIA_CONF="{conf}"\n        write_install_record')
        result = self.run_installer_shell(setup + "\nASSUME_YES=true\nrollback_install\n", extra_env=env)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertFalse(conf.exists())
        aside = list(conf.parent.glob("wille-nvidia.conf.wille-rolled-back-*"))
        self.assertEqual(len(aside), 1)
        self.assertIn("modeset=1", aside[0].read_text(encoding="utf-8"))
        self.assertIn("NVIDIA packages stay", result.stdout)

    def test_declining_the_rollback_changes_nothing(self) -> None:
        env = self.rollback_env()
        log = self.fake_systemctl(default="graphical.target", enabled=())
        result = self.run_installer_shell(
            self.ROLLBACK_SETUP + "\nask_yn() { return 1; }\nrollback_install\n", extra_env=env)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue((self.config_home / "hypr/new.txt").exists())
        self.assertTrue((self.root / "state/wille/last-install").exists())
        self.assertFalse(log.exists())

    def test_rollback_without_a_record_refuses(self) -> None:
        env = self.rollback_env()
        result = self.run_installer_shell("rollback_install", extra_env=env)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("nothing to roll back", result.stdout + result.stderr)

    def test_the_install_record_names_what_was_changed(self) -> None:
        env = self.rollback_env()
        result = self.run_installer_shell(self.ROLLBACK_SETUP + "\ncat \"$STATE_DIR/last-install\"\n", extra_env=env)
        out = result.stdout
        for line in ("backed_up=hypr", "fresh=waybar", "prev_target=multi-user.target",
                     "sddm_was_enabled=no", "disabled_dm=gdm", "sddm_theme=yes", "backup_enabled=yes"):
            self.assertIn(line, out)

    def test_a_good_backup_passes_the_restore_test(self) -> None:
        env = self.rollback_env()
        result = self.run_installer_shell(
            self.ROLLBACK_SETUP
            + "\necho 'return {}' > \"$BACKUP_DIR/hypr/ok.lua\"; echo 'echo hi' > \"$BACKUP_DIR/hypr/ok.sh\""
            + "\nwrite_backup_manifest\ntest_restore\n",
            extra_env=env)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Restore test passed", result.stdout)
        self.assertIn("match their recorded hashes", result.stdout)

    def test_a_damaged_backup_fails_the_restore_test(self) -> None:
        env = self.rollback_env()
        result = self.run_installer_shell(
            self.ROLLBACK_SETUP + "\nwrite_backup_manifest\necho tampered >> \"$BACKUP_DIR/hypr/old.txt\"\ntest_restore\n",
            extra_env=env)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("[FAIL]", result.stdout)

    def test_a_backup_with_broken_scripts_fails_the_restore_test(self) -> None:
        env = self.rollback_env()
        result = self.run_installer_shell(
            self.ROLLBACK_SETUP + "\necho 'if then' > \"$BACKUP_DIR/hypr/bad.sh\"\nwrite_backup_manifest\ntest_restore\n",
            extra_env=env)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("shell syntax error", result.stdout)

    def test_the_restore_test_without_any_backup_fails_clearly(self) -> None:
        env = self.rollback_env()
        result = self.run_installer_shell("test_restore", extra_env=env)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("no backup folder found", result.stdout)

    def test_the_installed_commit_is_recorded_for_the_update_check(self) -> None:
        env = self.rollback_env()
        env["WILLE_REPO_URL"] = "https://example.invalid/Wille.git"
        env.update(GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
        result = self.run_installer_shell(
            """
            mkdir -p "$CLONE_DIR" && cd "$CLONE_DIR" && git init -q && echo a > a && git add a && git commit -qm one
            cd "$HOME"
            record_installed_version
            cat "$STATE_DIR/installed-version"
            """,
            extra_env=env)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertRegex(result.stdout, r"commit=[0-9a-f]{40}")
        self.assertIn("repo=https://example.invalid/Wille.git", result.stdout)
        self.assertIn("dirty=no", result.stdout)


    # ── --dry-run and the snapshot offer ────────────────────────────

    def fake_system(self) -> Path:
        calls = self.root / "calls.log"
        self.write_executable("sudo", f'echo "sudo $@" >> {calls}\nexec "$@"\n')
        self.write_executable("pacman", 'if [ "$1" = -T ]; then [ "$2" = tesseract ] && exit 1; exit 0; fi\nexit 0\n')
        return calls

    def test_dry_run_reports_and_changes_nothing(self) -> None:
        calls = self.fake_system()
        (self.config_home / "hypr").mkdir()
        (self.config_home / "hypr" / "user.lua").write_text("-- mine\n")
        env = {**self.env, "PATH": f"{self.fake_bin}{os.pathsep}{self.env['PATH']}"}
        before = sorted(p.name for p in self.root.iterdir())
        done = subprocess.run(["/usr/bin/bash", str(INSTALLER), "--dry-run"], env=env, cwd=self.root,
                              text=True, capture_output=True, timeout=120, stdin=subprocess.DEVNULL)
        self.assertEqual(done.returncode, 0, done.stderr)
        out = done.stdout
        self.assertIn("+ tesseract", out)
        self.assertIn("replaced  hypr", out)
        self.assertIn("created   waybar", out)
        self.assertIn("kept      hypr/user.lua", out)
        self.assertIn("Nothing was changed", out)
        self.assertFalse(calls.exists(), "a dry run must never call sudo")
        self.assertEqual(sorted(p.name for p in self.root.iterdir()), before)   # temp checkout removed too
        self.assertEqual((self.config_home / "hypr" / "user.lua").read_text(), "-- mine\n")
        self.assertFalse(list(self.home.glob(".config-backup-*")))

    def test_dry_run_leaves_the_questions_and_checks_alone(self) -> None:
        text = INSTALLER.read_text(encoding="utf-8")
        main = text[text.index("main() {"):]
        self.assertLess(main.index("dry_run_report"), main.index("preflight"))

    def test_a_set_up_snapshot_tool_is_found_and_used_before_anything_else(self) -> None:
        calls = self.fake_system()
        self.write_executable("snapper", 'case "$1" in list-configs) echo "root  /" ;; *) echo "snapper $@" >> ' + str(calls) + ' ;; esac\n')
        done = self.run_installer_shell(
            """
            detect_snapshot_tool
            SNAPSHOT_TOOL=snapper
            take_snapshot
            """,
            extra_env={"PATH": f"{self.fake_bin}{os.pathsep}{self.env['PATH']}"},
        )
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("snapper", done.stdout)
        self.assertIn("sudo snapper -c root create --description Before Wille install", calls.read_text())
        text = INSTALLER.read_text(encoding="utf-8")
        main = text[text.index("main() {"):]
        self.assertLess(main.index("take_snapshot"), main.index("install_base"))

    def test_without_snapper_or_timeshift_nothing_is_offered(self) -> None:
        self.write_executable("snapper", 'exit 0\n')      # installed, but no root config
        done = self.run_installer_shell(
            "detect_snapshot_tool",
            extra_env={"PATH": f"{self.fake_bin}:/usr/bin:/bin"},
        )
        # timeshift may exist on the machine running the tests; only snapper's lack of a config matters.
        self.assertNotEqual(done.stdout.strip(), "snapper")

    def test_a_failed_snapshot_stops_the_install_unless_you_accept(self) -> None:
        self.fake_system()
        self.write_executable("snapper", "exit 1\n")
        for answer, code in (("n", 1), ("y", 0)):
            done = self.run_installer_shell(
                "SNAPSHOT_TOOL=snapper\ntake_snapshot",
                extra_env={"PATH": f"{self.fake_bin}{os.pathsep}{self.env['PATH']}"},
                stdin=answer + "\n",
            )
            self.assertEqual(done.returncode, code, (answer, done.stdout, done.stderr))

    def test_the_cli_flags_are_known(self) -> None:
        text = INSTALLER.read_text(encoding="utf-8")
        for flag in ("--rollback", "--test-restore", "--yes", "--dry-run"):
            self.assertIn(flag, text)

    def test_sddm_becomes_the_only_login_path(self) -> None:
        env = self.sddm_env()
        env["WILLE_GETTY_DROPIN_DIR"] = str(self.root / "systemd")
        log = self.fake_systemctl(default="multi-user.target", enabled=("gdm", "ly"))
        result = self.run_installer_shell(
            """
            INSTALL_SDDM_THEME=true
            BACKUP_OLD=false
            enforce_sddm_login
            """,
            extra_env=env,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        calls = log.read_text(encoding="utf-8").splitlines()
        self.assertIn("set-default graphical.target", calls)
        self.assertIn("disable gdm.service", calls)
        self.assertIn("disable ly.service", calls)
        self.assertNotIn("disable lightdm.service", calls)
        self.assertIn("enable --force sddm.service", calls)

    def test_a_graphical_target_is_left_alone(self) -> None:
        env = self.sddm_env()
        env["WILLE_GETTY_DROPIN_DIR"] = str(self.root / "systemd")
        log = self.fake_systemctl(default="graphical.target", enabled=())
        result = self.run_installer_shell("INSTALL_SDDM_THEME=true\nBACKUP_OLD=false\nenforce_sddm_login", extra_env=env)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotIn("set-default", log.read_text(encoding="utf-8"))

    def test_declining_sddm_changes_nothing_on_the_system(self) -> None:
        env = self.sddm_env()
        log = self.fake_systemctl(default="multi-user.target", enabled=("gdm",))
        result = self.run_installer_shell("INSTALL_SDDM_THEME=false\nenforce_sddm_login", extra_env=env)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertFalse(log.exists())

    def test_a_console_autologin_is_reported_not_removed(self) -> None:
        env = self.sddm_env()
        dropin = self.root / "systemd/getty@tty1.service.d"
        dropin.mkdir(parents=True)
        (dropin / "autologin.conf").write_text("ExecStart=-/sbin/agetty --autologin pdpe\n", encoding="utf-8")
        env["WILLE_GETTY_DROPIN_DIR"] = str(self.root / "systemd")
        self.fake_systemctl(default="graphical.target", enabled=())
        result = self.run_installer_shell("INSTALL_SDDM_THEME=true\nBACKUP_OLD=false\nenforce_sddm_login", extra_env=env)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("text-console autologin", result.stdout + result.stderr)
        self.assertTrue((dropin / "autologin.conf").exists())

    def test_profile_lines_that_start_hyprland_are_neutralised_with_a_backup(self) -> None:
        env = self.sddm_env()
        env["WILLE_GETTY_DROPIN_DIR"] = str(self.root / "systemd")
        self.fake_systemctl(default="graphical.target", enabled=())
        profile = self.home / ".bash_profile"
        original = (
            "export EDITOR=nano\n"
            "if [ -z \"$WAYLAND_DISPLAY\" ] && [ \"$XDG_VTNR\" = 1 ]; then\n"
            "  exec Hyprland\n"
            "fi\n"
            "# exec Hyprland stays a comment\n"
            "echo hyprland-is-nice\n"
        )
        profile.write_text(original, encoding="utf-8")
        (self.home / ".zprofile").write_text("exec start-hyprland\n", encoding="utf-8")
        result = self.run_installer_shell(
            """
            INSTALL_SDDM_THEME=true
            BACKUP_OLD=true
            enforce_sddm_login
            printf 'backup=%s\\n' "$BACKUP_DIR"
            """,
            extra_env=env,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        edited = profile.read_text(encoding="utf-8")
        self.assertIn(": # Disabled by Wille (SDDM starts Hyprland):", edited)
        self.assertNotRegex(edited, r"(?m)^\s*exec Hyprland")
        self.assertIn("# exec Hyprland stays a comment", edited)
        self.assertIn("echo hyprland-is-nice", edited)
        self.assertEqual(subprocess.run(["bash", "-n", str(profile)]).returncode, 0)
        self.assertIn("Disabled by Wille", (self.home / ".zprofile").read_text(encoding="utf-8"))
        backup_dir = Path(result.stdout.split("backup=")[1].splitlines()[0])
        self.assertEqual((backup_dir / "login-profile.bash_profile").read_text(encoding="utf-8"), original)

    def test_sddm_theme_is_installed_with_its_own_dropin_only(self) -> None:
        env = self.sddm_env()
        result = self.run_installer_shell(
            f"""
            INSTALL_SDDM_THEME=true
            mkdir -p "$CLONE_DIR/config"
            cp -r {REPO_ROOT}/config/sddm "$CLONE_DIR/config/"
            deploy_sddm_theme
            rm -rf "$CLONE_DIR"
            """,
            extra_env=env,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        theme = self.root / "sddm/themes/wille"
        for name in ("Main.qml", "Dtg.js", "theme.conf", "metadata.desktop"):
            self.assertTrue((theme / name).is_file(), name)
        self.assertEqual(
            (self.root / "sddm/conf.d/10-wille.conf").read_text(encoding="utf-8"),
            "[Theme]\nCurrent=wille\n",
        )
        self.assertEqual(sorted(p.name for p in (self.root / "sddm/conf.d").iterdir()), ["10-wille.conf"])
        # A copy stays beside the shell for the health check and `wille sddm`.
        kept = self.config_home / "wille/sddm-theme"
        for name in ("Main.qml", "Dtg.js", "theme.conf", "metadata.desktop"):
            self.assertEqual((kept / name).read_bytes(), (theme / name).read_bytes(), name)

    def test_sddm_theme_replaces_its_old_folder_and_warns_about_competing_settings(self) -> None:
        env = self.sddm_env()
        old = self.root / "sddm/themes/wille"
        old.mkdir(parents=True)
        (old / "stale.qml").write_text("old", encoding="utf-8")
        other_theme = self.root / "sddm/themes/other"
        other_theme.mkdir()
        (other_theme / "keep").write_text("keep", encoding="utf-8")
        main_conf = self.root / "sddm/sddm.conf"
        main_conf.write_text("[Theme]\nCurrent=breeze\n", encoding="utf-8")

        result = self.run_installer_shell(
            f"""
            INSTALL_SDDM_THEME=true
            mkdir -p "$CLONE_DIR/config"
            cp -r {REPO_ROOT}/config/sddm "$CLONE_DIR/config/"
            deploy_sddm_theme
            rm -rf "$CLONE_DIR"
            """,
            extra_env=env,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertFalse((old / "stale.qml").exists())
        self.assertTrue((old / "Main.qml").exists())
        self.assertEqual((other_theme / "keep").read_text(encoding="utf-8"), "keep")
        self.assertIn("may override Wille", result.stdout + result.stderr)
        self.assertIn("breeze", main_conf.read_text(encoding="utf-8"))

    def test_sddm_theme_is_skipped_when_declined_or_incomplete(self) -> None:
        env = self.sddm_env()
        result = self.run_installer_shell(
            "INSTALL_SDDM_THEME=false\ndeploy_sddm_theme",
            extra_env=env,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse((self.root / "sddm").exists())

        result = self.run_installer_shell(
            "INSTALL_SDDM_THEME=true\ndeploy_sddm_theme",
            extra_env=env,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("SDDM theme skipped", result.stdout + result.stderr)
        self.assertFalse((self.root / "sddm/conf.d/10-wille.conf").exists())

    def test_a_failed_clone_explains_itself_and_never_prompts_for_a_password(self) -> None:
        self.write_executable(
            "git",
            "#!/bin/sh\n"
            'echo "prompt=${GIT_TERMINAL_PROMPT:-unset}" > "$HOME/git-env"\n'
            "exit 128\n",
        )
        result = self.run_installer_shell(
            "clone_repo",
            extra_env={
                "PATH": f"{self.fake_bin}{os.pathsep}{self.env['PATH']}",
                "WILLE_REPO_URL": "https://example.invalid/Wille.git",
            },
        )
        self.assertNotEqual(result.returncode, 0)
        output = result.stdout + result.stderr
        self.assertIn("Could not clone https://example.invalid/Wille.git", output)
        self.assertIn("gh auth setup-git", output)
        self.assertEqual((self.home / "git-env").read_text(encoding="utf-8").strip(), "prompt=0")

    def test_shipped_files_name_no_placeholder_account(self) -> None:
        for name in ("install.sh", "README.md", "docs/versions.md"):
            self.assertNotIn("YOUR_GITHUB_USER", (REPO_ROOT / name).read_text(encoding="utf-8"), name)

    def test_wallpaper_client_and_daemon_are_both_required(self) -> None:
        empty_bin = self.root / "empty-bin"
        empty_bin.mkdir()
        missing = self.run_installer_shell(
            f'PATH="{empty_bin}"\nvalidate_wallpaper_runtime\n'
        )
        self.assertNotEqual(missing.returncode, 0)
        self.assertIn("awww was not installed", missing.stderr)

        self.write_executable("awww", "#!/bin/sh\nexit 0\n")
        self.write_executable("awww-daemon", "#!/bin/sh\nexit 0\n")
        present = self.run_installer_shell(
            f'PATH="{self.fake_bin}"\nvalidate_wallpaper_runtime\n'
        )
        self.assertEqual(present.returncode, 0, present.stderr)


    def fake_sudo(self) -> None:
        self.write_executable("sudo", '#!/bin/sh\n[ "$1" = "-n" ] && shift\nexec "$@"\n')

    def shell_env(self) -> dict[str, str]:
        self.fake_sudo()
        return {"PATH": f"{self.fake_bin}{os.pathsep}{self.env['PATH']}"}

    @staticmethod
    def commands_file(content: str) -> str:
        """Shell that writes packages/commands.txt into the installer's own clone folder and checks it."""
        return f'mkdir -p "$CLONE_DIR/packages"\ncat > "$CLONE_DIR/packages/commands.txt" <<\'EOF\'\n{content}EOF\nverify_dependencies\n'

    def manifest_packages(self, name: str = "pacman.txt") -> set[str]:
        lines = (REPO_ROOT / "packages" / name).read_text(encoding="utf-8").splitlines()
        return {line.strip() for line in lines if line.strip() and not line.lstrip().startswith("#")}

    def test_every_listed_program_comes_from_a_listed_package(self) -> None:
        packages = self.manifest_packages()
        rows = [l for l in (REPO_ROOT / "packages/commands.txt").read_text(encoding="utf-8").splitlines()
                if l.strip() and not l.lstrip().startswith("#")]
        self.assertGreater(len(rows), 20)
        for row in rows:
            program, package, need = [part.strip() for part in row.split("|")]
            self.assertIn(package, packages, f"{program}: {package} is not in packages/pacman.txt")
            self.assertIn(need, ("required", "optional"), row)

    def test_the_helpers_base_programs_are_in_the_manifest(self) -> None:
        packages = self.manifest_packages()
        for package in ("python", "pciutils", "libpulse", "fontconfig", "glib2", "xdg-desktop-portal",
                        "qt6-declarative", "qt6-svg", "xorg-xwayland", "kdeconnect", "power-profiles-daemon"):
            self.assertIn(package, packages)

    def test_a_missing_program_is_installed_from_its_package(self) -> None:
        env = self.shell_env()
        log = self.root / "pacman.log"
        # pacman "installs" by creating the program it is asked for.
        self.write_executable("pacman", f'''#!/bin/sh
echo "$*" >> "{log}"
for p in "$@"; do case "$p" in -*) ;; *) touch "{self.fake_bin}/prog-of-$p"; chmod +x "{self.fake_bin}/prog-of-$p" ;; esac; done
exit 0
''')
        result = self.run_installer_shell(
            self.commands_file("# comment\nprog-of-alpha | alpha | required\nprog-of-beta | beta | optional\n"),
            extra_env=env)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        text = log.read_text(encoding="utf-8")
        self.assertIn("alpha", text)
        self.assertIn("beta", text)
        self.assertIn("Every program Wille calls is installed", result.stdout)

    def test_a_required_program_that_stays_missing_stops_the_install(self) -> None:
        env = self.shell_env()
        self.write_executable("pacman", "#!/bin/sh\nexit 0\n")      # installs nothing
        result = self.run_installer_shell(
            self.commands_file("prog-never-there | ghost | required\nprog-also-absent | ghost2 | optional\n"),
            extra_env=env)
        self.assertNotEqual(result.returncode, 0)
        output = result.stdout + result.stderr
        self.assertIn("prog-never-there", output)
        self.assertIn("Nothing was deployed", output)

    def test_an_optional_program_that_stays_missing_only_warns(self) -> None:
        env = self.shell_env()
        self.write_executable("pacman", "#!/bin/sh\nexit 0\n")
        result = self.run_installer_shell(self.commands_file("prog-absent | ghost | optional\n"), extra_env=env)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("Optional programs still missing", result.stdout)

    def test_a_failed_bulk_install_finds_the_package_and_uses_an_aur_helper(self) -> None:
        env = self.shell_env()
        log = self.root / "calls.log"
        # pacman refuses the list and the package "aurpkg"; the others pass one by one.
        self.write_executable("pacman", f'''#!/bin/sh
echo "pacman $*" >> "{log}"
case "$*" in *aurpkg*) exit 1 ;; esac
exit 0
''')
        self.write_executable("paru", f'#!/bin/sh\necho "paru $*" >> "{log}"\nexit 0\n')
        result = self.run_installer_shell("install_repo_packages good aurpkg also-good", extra_env=env)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        text = log.read_text(encoding="utf-8")
        self.assertIn("paru -S --needed --noconfirm aurpkg", text)
        self.assertIn("came from the AUR", result.stdout)

    def test_a_package_nobody_has_is_named_in_the_error(self) -> None:
        env = self.shell_env()
        self.write_executable("pacman", '#!/bin/sh\ncase "$*" in *ghostpkg*) exit 1 ;; esac\nexit 0\n')
        result = self.run_installer_shell("install_repo_packages good ghostpkg", extra_env=env)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("ghostpkg", result.stdout + result.stderr)

    def test_the_system_update_is_asked_in_latest_mode_only_and_runs_before_the_packages(self) -> None:
        text = INSTALLER.read_text(encoding="utf-8")
        self.assertIn("pacman -Syu", text)
        ask = text.index('ask_yn "Update the system first')
        self.assertIn("if ! $PINNED_MODE; then", text[ask - 80:ask])
        self.assertLess(text.index('log "Updating the system first'), text.index('log "Installing ${#pacman_pkgs[@]} pacman packages'))

    def test_the_phone_ports_are_opened_only_when_a_firewall_is_active_and_asked(self) -> None:
        env = self.shell_env()
        log = self.root / "fw.log"
        self.write_executable("ufw", f'#!/bin/sh\necho "ufw $*" >> "{log}"\n[ "$1" = status ] && echo "Status: active"\nexit 0\n')
        result = self.run_installer_shell("detect_firewall && echo KIND=$FIREWALL_KIND", extra_env=env)
        self.assertIn("KIND=ufw", result.stdout)
        result = self.run_installer_shell("OPEN_PHONE_PORTS=false\nopen_phone_ports", extra_env=env)
        self.assertFalse(log.exists() and "allow" in log.read_text(encoding="utf-8"))
        result = self.run_installer_shell("OPEN_PHONE_PORTS=true\nFIREWALL_KIND=ufw\nopen_phone_ports", extra_env=env)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        text = log.read_text(encoding="utf-8")
        self.assertIn("ufw allow 1714:1764/tcp", text)
        self.assertIn("ufw allow 1714:1764/udp", text)

    def test_main_checks_the_programs_right_after_the_packages(self) -> None:
        text = INSTALLER.read_text(encoding="utf-8")
        main = text[text.index("main() {"):]
        self.assertLess(main.index("install_packages"), main.index("verify_dependencies"))
        self.assertLess(main.index("verify_dependencies"), main.index("deploy_configs"))
        self.assertIn("open_phone_ports", main)


if __name__ == "__main__":
    unittest.main()
