"""Crea una copia lógica cifrada antes de guardarla. No abre ni restaura bases.

Requiere pg_dump, OpenSSL 3, un destino local privado y un certificado RSA
de respaldo cuya huella SHA-256 se haya comprobado por un canal independiente.
Nunca se ejecuta por defecto en Render ni recibe contraseñas por argumentos.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pg-bin",type=Path,required=True)
    p.add_argument("--certificado",type=Path,required=True)
    p.add_argument("--huella",required=True,help="Huella SHA-256 del certificado público, verificada")
    p.add_argument("--host-esperado",required=True)
    p.add_argument("--base-esperada",required=True)
    p.add_argument("--salida",type=Path,required=True)
    a=p.parse_args()
    fingerprint=a.huella.replace(":","").upper()
    if not re.fullmatch(r"[0-9A-F]{64}",fingerprint):
        p.error("Indica la huella SHA-256 completa del certificado.")
    if not re.fullmatch(r"[A-Za-z0-9_.-]+",a.host_esperado) or not re.fullmatch(r"[A-Za-z0-9_]+",a.base_esperada):
        p.error("Host/base deben ser valores individuales, no DSN ni listas.")
    if os.environ.get("PGHOST")!=a.host_esperado or os.environ.get("PGDATABASE")!=a.base_esperada:
        p.error("PGHOST/PGDATABASE no coinciden con el origen declarado; abortado.")
    if any(os.environ.get(k) for k in ("PGSERVICE","PGSERVICEFILE","PGHOSTADDR","PGOPTIONS")):
        p.error("Retira las variables que podrían redirigir o modificar la conexión.")
    if a.host_esperado not in {"127.0.0.1","localhost"} and os.environ.get("PGSSLMODE")!="verify-full":
        p.error("Para un origen remoto se requiere TLS verify-full y su CA confiable.")
    if not a.certificado.is_file() or a.certificado.is_symlink():
        p.error("El certificado público debe existir y no ser un enlace simbólico.")
    if a.salida.suffix!=".cms" or a.salida.exists() or a.salida.is_symlink() or not a.salida.parent.is_dir():
        p.error("Especifica un archivo nuevo .cms en un directorio existente; no se sobrescribe.")
    dest=a.salida.parent.resolve(strict=True)
    if a.salida.parent.is_symlink() or dest.stat().st_mode & 0o077:
        p.error("El destino debe ser un directorio privado (permisos 0700).")
    target=dest/a.salida.name
    cert=str(a.certificado.resolve())
    der=subprocess.run(["openssl","x509","-in",cert,"-outform","DER"],capture_output=True,check=False)
    vigente=subprocess.run(["openssl","x509","-in",cert,"-checkend","0","-noout"],
                           stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    if der.returncode or vigente.returncode or hashlib.sha256(der.stdout).hexdigest().upper()!=fingerprint:
        p.error("El certificado está vencido, es inválido o no coincide con la huella verificada.")
    fd,temp=tempfile.mkstemp(prefix=".rfm-cifrado-",suffix=".partial",dir=dest)
    temp=Path(temp)
    try:
        started=datetime.now(timezone.utc)
        with os.fdopen(fd,"wb") as out:
            # El dump fluye directamente al cifrador. Nunca existe un archivo
            # temporal sin cifrar. CMS AuthEnvelopedData: AES-256-GCM y
            # transporte de clave RSA-OAEP SHA-256. La confianza se ancla
            # en el certificado exacto validado por el operador.
            dump=subprocess.Popen([str(a.pg_bin.resolve()/"pg_dump"),"-Fc","--no-owner","--no-acl","--no-password",
                  "--dbname",a.base_esperada],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
            try:
                enc=subprocess.Popen(["openssl","cms","-encrypt","-binary","-aes-256-gcm","-stream",
                    "-outform","DER","-recip",cert,"-keyopt","rsa_padding_mode:oaep","-keyopt","rsa_oaep_md:sha256"],
                    stdin=dump.stdout,stdout=out,stderr=subprocess.DEVNULL)
                dump.stdout.close()
                enc_rc=enc.wait()
                dump_rc=dump.wait()
            finally:
                if dump.poll() is None:
                    dump.kill()
                    dump.wait()
            if enc_rc or dump_rc:
                raise RuntimeError("Falló pg_dump o el cifrado; no se publicó ninguna copia.")
            out.flush()
            os.fsync(out.fileno())
        if not temp.stat().st_size:
            raise RuntimeError("Copia cifrada vacía.")
        with temp.open("rb") as f:
            digest=hashlib.file_digest(f,"sha256").hexdigest()
        # link falla si apareció el destino, incluso en una carrera: no reemplaza.
        os.link(temp,target)
        print(json.dumps(dict(archivo=target.name,sha256=digest,bytes=target.stat().st_size,
            iniciado_utc=started.isoformat(),terminado_utc=datetime.now(timezone.utc).isoformat()),ensure_ascii=False))
    finally:
        temp.unlink(missing_ok=True)


if __name__=="__main__":
    main()
