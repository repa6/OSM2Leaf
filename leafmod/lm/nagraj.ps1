# leafmod: zapis obrazu karty na dysk fizyczny (uruchamiane z uprawnieniami administratora).
# -Disk N  -Image plik.img  -Log plik.log  [-Verify]
param([int]$Disk, [string]$Image, [string]$Log, [switch]$Verify)
$ErrorActionPreference = 'Stop'
function Bar($p) { $n = [int]($p / 5); return '[' + ('#' * $n) + ('.' * (20 - $n)) + ']' }
function L($t) { $line = "$(Get-Date -Format 'HH:mm:ss') $t"; Write-Host $line; Add-Content -Path $Log -Value $line -Encoding UTF8 }

Add-Type -TypeDefinition @'
using System;
using System.IO;
using System.Runtime.InteropServices;
using Microsoft.Win32.SafeHandles;
public static class LmDisk {
    [DllImport("kernel32.dll", SetLastError=true, CharSet=CharSet.Unicode)]
    public static extern SafeFileHandle CreateFile(string name, uint access, uint share, IntPtr sa, uint disp, uint flags, IntPtr tmpl);
    [DllImport("kernel32.dll", SetLastError=true)]
    public static extern bool DeviceIoControl(SafeFileHandle h, uint code, IntPtr inb, uint inl, IntPtr outb, uint outl, out uint ret, IntPtr ov);
    public const uint GENERIC_READ = 0x80000000, GENERIC_WRITE = 0x40000000, SHARE_RW = 3, OPEN_EXISTING = 3;
    public const uint FSCTL_LOCK_VOLUME = 0x90018, FSCTL_DISMOUNT_VOLUME = 0x90020, IOCTL_DISK_UPDATE_PROPERTIES = 0x70140;
    public static SafeFileHandle Open(string n, bool write, bool writeThrough) {
        uint flags = writeThrough ? 0x80000000u : 0u;
        var h = CreateFile(n, GENERIC_READ | (write ? GENERIC_WRITE : 0), SHARE_RW, IntPtr.Zero, OPEN_EXISTING, flags, IntPtr.Zero);
        if (h.IsInvalid) throw new IOException(n + ": blad " + Marshal.GetLastWin32Error());
        return h;
    }
    public static bool Ctl(SafeFileHandle h, uint code) { uint r; return DeviceIoControl(h, code, IntPtr.Zero, 0, IntPtr.Zero, 0, out r, IntPtr.Zero); }
    public static long Diff(byte[] a, byte[] b, int n) { for (int i = 0; i < n; i++) if (a[i] != b[i]) return i; return -1; }
}
'@

try {
    Set-Content -Path $Log -Value '' -Encoding UTF8
    $d = Get-Disk -Number $Disk
    L "dysk $Disk : $($d.FriendlyName), $($d.BusType), $([math]::Round($d.Size/1e9,1)) GB, boot=$($d.IsBoot) system=$($d.IsSystem)"
    if ($d.IsBoot -or $d.IsSystem) { throw 'to dysk systemowy - przerywam' }
    if ($d.Size -lt 7.5e9 -or $d.Size -gt 64.5e9) { throw 'nieoczekiwana wielkość dysku - przerywam' }
    $len = (Get-Item -LiteralPath $Image).Length
    if ($len -gt $d.Size) { throw 'obraz większy niż karta' }
    if ($len % 512) { throw 'wielkość obrazu nie jest wielokrotnością 512 B' }
    L "obraz: $Image ($len B)"

    # odmontuj i zablokuj woluminy z tego dysku
    $locks = @()
    foreach ($p in (Get-Partition -DiskNumber $Disk -ErrorAction SilentlyContinue)) {
        if ([int][char]$p.DriveLetter -gt 0) {
            $vh = [LmDisk]::Open("\\.\$($p.DriveLetter):", $true, $false)
            $lk = [LmDisk]::Ctl($vh, [LmDisk]::FSCTL_LOCK_VOLUME)
            $dm = [LmDisk]::Ctl($vh, [LmDisk]::FSCTL_DISMOUNT_VOLUME)
            if (-not $lk) { L "uwaga: nie udało się zablokować $($p.DriveLetter): (zamknij okna Eksploratora z tą kartą)" }
            $locks += $vh
            L "wolumin $($p.DriveLetter): odmontowany"
        }
    }
    $h = [LmDisk]::Open("\\.\PhysicalDrive$Disk", $true, $true)   # write-through
    $out = New-Object System.IO.FileStream($h, [System.IO.FileAccess]::ReadWrite, 1, $false)
    $in = [System.IO.File]::OpenRead($Image)
    $buf = New-Object byte[] (4MB)
    $done = 0; $t0 = Get-Date; $last = -1
    while (($n = $in.Read($buf, 0, $buf.Length)) -gt 0) {
        if ($n % 512) { $n2 = $n + (512 - $n % 512); [Array]::Clear($buf, $n, $n2 - $n); $n = $n2 }
        $out.Write($buf, 0, $n); $done += $n
        $pct = [int](100 * $done / $len)
        if ($pct -ne $last) {
            $mbs = $done / 1MB / [math]::Max(1, ((Get-Date) - $t0).TotalSeconds)
            $Host.UI.RawUI.WindowTitle = ("leafmod: zapis {0}% ({1:N0} MB/s)" -f $pct, $mbs)
            if ($pct % 10 -eq 0) { L ("zapis {0} {1,3}% ({2:N0} MB/s)" -f (Bar $pct), $pct, $mbs) }
            $last = $pct
        }
    }
    $out.Flush(); $in.Close()
    L "zapisano $done B"
    if ($Verify) {
        L 'sprawdzanie: odczyt karty i porównanie z obrazem'
        $out.Seek(0, 'Begin') | Out-Null
        $in = [System.IO.File]::OpenRead($Image)
        $a = New-Object byte[] (4MB); $b = New-Object byte[] (4MB); $pos = 0; $bad = $false; $lastv = -1
        while ($pos -lt $len) {
            $n = $in.Read($a, 0, $a.Length)
            $m = $n; if ($m % 512) { $m += 512 - $m % 512 }
            $got = 0; while ($got -lt $m) { $r = $out.Read($b, $got, $m - $got); if ($r -le 0) { break }; $got += $r }
            $i = [LmDisk]::Diff($a, $b, $n)
            if ($i -ge 0 -or $got -lt $n) { $bad = $true; L "RÓŻNICA w okolicy bajtu $($pos + [math]::Max($i,0))"; break }
            $pos += $n
            $vp = [int](100 * $pos / $len)
            $Host.UI.RawUI.WindowTitle = "leafmod: sprawdzanie $vp%"
            if ($vp -ne $lastv -and $vp % 10 -eq 0) { L ("sprawdzanie {0} {1,3}%" -f (Bar $vp), $vp); $lastv = $vp }
        }
        $in.Close()
        if (-not $bad) { L 'ZGODNA: karta = obraz' } else { throw 'karta różni się od obrazu' }
    }
    [void][LmDisk]::Ctl($h, [LmDisk]::IOCTL_DISK_UPDATE_PROPERTIES)
    $out.Close()
    foreach ($vh in $locks) { $vh.Close() }
    Update-Disk -Number $Disk -ErrorAction SilentlyContinue
    L 'GOTOWE'
    $Host.UI.RawUI.WindowTitle = 'leafmod: GOTOWE'
} catch {
    L "BŁĄD: $($_.Exception.Message)"
}
Write-Host ''
Read-Host 'Naciśnij Enter, żeby zamknąć to okno'
