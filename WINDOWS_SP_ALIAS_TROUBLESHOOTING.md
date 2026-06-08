# Windows PowerShell에서 `sp` 명령이 `Value:`를 묻는 문제 해결

Windows PowerShell에서 stockprompt를 설치한 뒤 아래처럼 입력했는데,

```powershell
sp prompt list
sp skill sync
sp screen weekly
sp db init
sp --help
```

다음과 같이 `Value:` 또는 `Name:`을 추가로 입력하라고 나오면 stockprompt가 실행된 것이 아닙니다.

```text
cmdlet Set-ItemProperty(명령 파이프라인 위치 1)
다음 매개 변수에 대한 값을 제공하십시오.
Value:
```

## 원인

PowerShell에는 기본적으로 `sp`라는 짧은 별칭(alias)이 있습니다.

```powershell
sp -> Set-ItemProperty
```

즉 PowerShell에서 `sp prompt list`를 입력하면 stockprompt의 `sp.exe`가 아니라 PowerShell 기본 명령인 `Set-ItemProperty`가 먼저 실행됩니다.

`Set-ItemProperty`는 파일, 레지스트리, 설정 항목의 속성 값을 바꾸는 PowerShell cmdlet입니다. 그래서 stockprompt 명령처럼 보이는 `prompt list`, `skill sync` 등을 인자로 받으면 필요한 `Name`, `Value` 값이 빠졌다고 판단하고 추가 입력을 요구합니다.

## 증상 확인

아래 명령으로 현재 `sp`가 무엇을 가리키는지 확인할 수 있습니다.

```powershell
Get-Alias sp
```

문제가 있는 경우 다음처럼 보입니다.

```text
CommandType Name Definition
----------- ---- ----------
Alias       sp   Set-ItemProperty
```

stockprompt 실행파일이 실제로 존재하는지도 확인할 수 있습니다.

```powershell
Get-Command .\.venv\Scripts\sp.exe
```

## 즉시 우회 방법

가장 확실한 방법은 `sp` 대신 실행파일 경로를 직접 쓰는 것입니다.

```powershell
.\.venv\Scripts\sp.exe prompt list
.\.venv\Scripts\sp.exe skill sync
.\.venv\Scripts\sp.exe db init
```

또는 가상환경이 활성화되어 있고 `.venv\Scripts`가 PATH에 잡혀 있다면 `sp.exe`처럼 확장자를 붙여 실행할 수도 있습니다.

```powershell
sp.exe prompt list
```

PowerShell의 alias 이름은 `sp`이고, 실행파일 이름은 `sp.exe`이므로 확장자를 붙이면 외부 실행파일을 더 명확하게 부를 수 있습니다.

## 현재 PowerShell 창에서만 해결

현재 창에서만 `sp`를 stockprompt 명령으로 쓰고 싶다면 PowerShell 기본 alias를 제거합니다.

```powershell
Remove-Item Alias:sp -Force
```

그 다음 다시 실행합니다.

```powershell
sp prompt list
```

주의할 점은 이 방법은 현재 PowerShell 창에만 적용된다는 것입니다. 새 PowerShell 창을 열면 기본 alias가 다시 생길 수 있습니다.

## 영구 해결 방법

새 PowerShell 창에서도 항상 `sp`가 stockprompt를 실행하게 하려면 PowerShell 프로필에 설정을 추가합니다.

아래 명령을 PowerShell에서 한 번 실행하세요.

```powershell
$profilePath = $PROFILE.CurrentUserAllHosts
New-Item -ItemType Directory -Force -Path (Split-Path $profilePath) | Out-Null

$block = @'

# BEGIN stockprompt sp
Remove-Item Alias:sp -Force -ErrorAction SilentlyContinue
function global:sp {
    & 'C:\Users\insideinfo\stockprompt\.venv\Scripts\sp.exe' @args
}
# END stockprompt sp
'@

Add-Content -Path $profilePath -Value $block -Encoding UTF8
. $profilePath
```

다른 사용자 PC에서는 경로의 사용자 이름만 본인 환경에 맞게 바꾸면 됩니다.

예를 들어 stockprompt가 `C:\Users\minsu\stockprompt`에 있다면 이 부분을 바꿉니다.

```powershell
& 'C:\Users\minsu\stockprompt\.venv\Scripts\sp.exe' @args
```

설정 후에는 새 PowerShell 창에서 다음 명령이 바로 동작해야 합니다.

```powershell
sp --help
sp prompt list
sp skill sync
```

## `Set-ItemProperty` alias를 지워도 괜찮은가?

대부분의 경우 괜찮습니다.

`Remove-Item Alias:sp -Force`는 `Set-ItemProperty` 명령 자체를 삭제하는 것이 아니라, `sp`라는 짧은 별칭만 제거합니다.

아래 정식 명령은 계속 정상 동작합니다.

```powershell
Set-ItemProperty -Path ... -Name ... -Value ...
```

영향을 받을 수 있는 경우는 본인이나 기존 스크립트가 `sp`를 `Set-ItemProperty` 의미로 직접 사용하고 있을 때뿐입니다.

예를 들어 이런 스크립트가 있다면:

```powershell
sp -Path HKCU:\Software\Example -Name Enabled -Value 1
```

아래처럼 정식 이름으로 바꾸면 됩니다.

```powershell
Set-ItemProperty -Path HKCU:\Software\Example -Name Enabled -Value 1
```

일반 사용자 작업에서는 `sp`를 `Set-ItemProperty`의 별칭으로 직접 쓰는 경우가 드물고, 정식 명령 이름을 쓰는 편이 더 명확합니다. 따라서 stockprompt를 자주 쓴다면 `sp` 별칭을 stockprompt 용도로 바꾸는 것이 실용적입니다.

## 되돌리기

PowerShell 프로필에 추가한 설정을 되돌리고 싶다면 프로필 파일을 엽니다.

```powershell
notepad $PROFILE.CurrentUserAllHosts
```

아래 블록을 삭제하고 저장합니다.

```powershell
# BEGIN stockprompt sp
Remove-Item Alias:sp -Force -ErrorAction SilentlyContinue
function global:sp {
    & 'C:\Users\insideinfo\stockprompt\.venv\Scripts\sp.exe' @args
}
# END stockprompt sp
```

새 PowerShell 창을 열면 기본 `sp -> Set-ItemProperty` alias가 다시 사용됩니다.

## 추천 사용법

공유용 문서나 초보자 안내에서는 가장 안전하게 아래 형태를 권장합니다.

```powershell
.\.venv\Scripts\sp.exe prompt list
```

본인 PC에서 stockprompt를 자주 쓴다면 영구 설정을 적용한 뒤 아래처럼 짧게 쓰면 됩니다.

```powershell
sp prompt list
```

