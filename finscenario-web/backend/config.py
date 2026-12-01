import os
import shlex


def setting(name, env_files=()):
    value = os.environ.get(name, "").strip()
    return value or file_setting(name, env_files)


def file_setting(name, env_files):
    for path in env_files:
        try:
            lines = path.read_text(encoding="utf-8-sig").splitlines()
        except FileNotFoundError:
            continue
        except (OSError, UnicodeError):
            raise RuntimeError("환경 설정 파일을 읽을 수 없습니다.") from None
        for line in lines:
            field, separator, raw_value = line.strip().removeprefix("export ").partition("=")
            if separator and field.strip() == name:
                try:
                    values = shlex.split(raw_value, comments=True)
                except ValueError:
                    values = []
                if len(values) > 1 or (not values and raw_value.strip() and not raw_value.lstrip().startswith("#")):
                    raise RuntimeError(f"{name} 환경 설정 형식을 확인해 주세요.") from None
                if values and values[0].strip():
                    return values[0].strip()
                break
    return ""
