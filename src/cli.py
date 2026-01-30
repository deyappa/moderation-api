"""
CLI principal del sistema de moderación
"""
# IMPORTANTE: Configurar threads ANTES de importar numpy/torch/faiss
# Evita race conditions, deadlocks y segfaults en macOS por conflictos
# entre OpenMP, BLAS, Accelerate y los threads internos de las librerías
import os

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")
os.environ.setdefault("VECLIB_MAXIMUM_THREADS", "1")  # macOS Accelerate
os.environ.setdefault("NUMEXPR_NUM_THREADS", "1")

from datetime import datetime, timedelta
from typing import Optional

import typer
from rich.console import Console
from rich.table import Table

from src.config.logger import logger
from src.config.settings import settings

app = typer.Typer(
    name="moderation", help="Sistema de Moderación de Tickets Deyappa", add_completion=False
)
console = Console()


@app.command()
def process_day(
    date: Optional[str] = typer.Argument(
        None, help="Fecha a procesar (YYYY-MM-DD). Por defecto procesa el día anterior"
    ),
    dryrun: bool = typer.Option(False, "--dryrun", help="Dry-run: no escribe en DynamoDB ni S3"),
    safe: bool = typer.Option(False, "--safe", help="Safe mode: no modifica bills"),
    skip_duplicates: bool = typer.Option(False, "--skip-duplicates", help="Omitir detección de duplicados"),
    skip_eans: bool = typer.Option(False, "--skip-eans", help="Omitir normalización/matching de EANs"),
    basic: bool = typer.Option(False, "--basic", help="Usar matching básico (sin embeddings/FAISS)"),
    no_download: bool = typer.Option(False, "--no-download", help="No descargar reportes localmente"),
):
    """
    Procesa los tickets del día especificado

    Ejecuta el pipeline completo:
    1. Lee datos de DynamoDB
    2. Detecta duplicados
    3. Normaliza EANs
    4. Hace matching de productos (avanzado con embeddings o básico)
    5. Aplica promociones
    6. Genera reportes
    7. Actualiza DynamoDB
    8. Descarga reportes localmente (opcional)
    """
    # Determinar fecha
    if date is None:
        process_date = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
    else:
        process_date = date

    console.print(f"\n[bold blue]🚀 Iniciando procesamiento para {process_date}[/bold blue]\n")

    # Mostrar modo de ejecución
    if dryrun:
        console.print(
            "[bold yellow]🔒 MODO DRY-RUN: Solo procesamiento, SIN escritura en DynamoDB ni S3[/bold yellow]\n"
        )
    elif safe:
        console.print(
            "[bold cyan]🛡️ MODO SAFE: Guarda en moderation-* pero NO modifica bills[/bold cyan]\n"
        )
    else:
        console.print(
            "[bold red]⚠️ MODO COMPLETO: Escribirá en TODAS las tablas incluyendo bills[/bold red]\n"
        )

    if basic:
        console.print("[yellow]⚠️  Usando matching básico (sin embeddings)[/yellow]\n")
    else:
        console.print("[cyan]🧠 Usando matching avanzado (embeddings + FAISS)[/cyan]\n")

    try:
        # Ejecutar pipeline
        from src.services.moderation_pipeline import ModerationPipeline

        pipeline = ModerationPipeline()
        stats = pipeline.run(
            date=process_date,
            skip_duplicates=skip_duplicates,
            skip_eans=skip_eans,
            use_advanced_matching=not basic,
            dry_run=dryrun,
            safe_mode=safe,
        )

        console.print("\n[bold green]✅ Proceso completado exitosamente[/bold green]\n")

        # Mostrar resumen de lo que se escribió
        if dryrun:
            console.print("[bold yellow]📋 Resumen DRY-RUN:[/bold yellow]")
            console.print("   • ✅ Datos leídos de DynamoDB")
            console.print("   • ✅ Procesamiento completado")
            console.print("   • ❌ NO se escribió en DynamoDB")
            console.print("   • ❌ NO se subieron reportes a S3")
            console.print("   • ✅ Reportes disponibles localmente\n")
        elif safe:
            console.print("[bold cyan]📋 Resumen SAFE MODE:[/bold cyan]")
            console.print("   • ✅ Datos leídos de DynamoDB")
            console.print("   • ✅ Resultados guardados en moderation-results")
            console.print("   • ✅ EANs guardados en moderation-results")
            console.print("   • ✅ Batch run guardado en moderation-batch-runs")
            console.print("   • ✅ Reportes subidos a S3")
            console.print("   • 🛡️ Tabla 'bills' NO fue modificada\n")
        else:
            console.print("[bold green]📋 Resumen COMPLETO:[/bold green]")
            console.print("   • ✅ Datos leídos de DynamoDB")
            console.print("   • ✅ Resultados guardados en moderation-results")
            console.print("   • ✅ EANs guardados en moderation-results")
            console.print("   • ✅ Batch run guardado en moderation-batch-runs")
            console.print("   • ✅ Reportes subidos a S3")
            console.print(
                f"   • ⚠️ Tabla 'bills' actualizada ({stats.get('tickets_duplicated', 0)} duplicados)\n"
            )

        # Mostrar ubicación de reportes
        if not no_download:
            from pathlib import Path

            output_dir = Path("output") / process_date.replace("-", "_")
            if output_dir.exists():
                console.print(f"[bold cyan]📁 Reportes disponibles en:[/bold cyan]")
                console.print(f"   {output_dir.absolute()}\n")

                # Listar archivos
                excel_files = list(output_dir.glob("*.xlsx"))
                if excel_files:
                    console.print("[bold]Archivos generados:[/bold]")
                    for file in sorted(excel_files):
                        size_mb = file.stat().st_size / (1024 * 1024)
                        console.print(f"   • {file.name} ({size_mb:.2f} MB)")
                    console.print()

    except Exception as e:
        console.print(f"\n[bold red]❌ Error: {e}[/bold red]\n")
        logger.exception("Error en procesamiento")
        raise typer.Exit(code=1)


@app.command()
def download_reports(date: str = None, output_dir: str = None):
    """
    Descarga reportes desde S3 a directorio local

    Descarga todos los reportes Excel generados para una fecha específica.
    """
    from pathlib import Path
    import boto3
    from botocore.exceptions import ClientError

    # Determinar fecha
    if date is None:
        target_date = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
    else:
        target_date = date

    # Determinar directorio de salida
    if output_dir is None:
        output_path = Path("output") / target_date.replace("-", "_")
    else:
        output_path = Path(output_dir)

    output_path.mkdir(parents=True, exist_ok=True)

    console.print(f"\n[bold blue]📥 Descargando reportes para {target_date}[/bold blue]\n")
    console.print(f"[cyan]Destino:[/cyan] {output_path.absolute()}\n")

    try:
        # Cliente S3 - usar profile SSO si está configurado
        if settings.aws_profile:
            session = boto3.Session(
                profile_name=settings.aws_profile, region_name=settings.aws_region
            )
            s3 = session.client("s3")
        elif settings.aws_access_key_id and settings.aws_secret_access_key:
            s3 = boto3.client(
                "s3",
                region_name=settings.aws_region,
                aws_access_key_id=settings.aws_access_key_id,
                aws_secret_access_key=settings.aws_secret_access_key,
            )
        else:
            s3 = boto3.client("s3", region_name=settings.aws_region)

        # Listar archivos en S3
        prefix = f"reports/{target_date}/"
        response = s3.list_objects_v2(Bucket=settings.s3_reports_bucket, Prefix=prefix)

        if "Contents" not in response:
            console.print(f"[yellow]⚠️  No se encontraron reportes para {target_date}[/yellow]")
            return

        files = response["Contents"]
        console.print(f"[green]Encontrados {len(files)} archivos:[/green]\n")

        # Descargar cada archivo
        for file in files:
            key = file["Key"]
            filename = Path(key).name

            if not filename:  # Omitir directorios
                continue

            local_file = output_path / filename
            size_mb = file["Size"] / (1024 * 1024)

            console.print(f"   📄 {filename} ({size_mb:.2f} MB)... ", end="")

            s3.download_file(settings.s3_reports_bucket, key, str(local_file))

            console.print("[green]✓[/green]")

        console.print(f"\n[bold green]✅ Descarga completada[/bold green]")
        console.print(f"[cyan]Archivos en:[/cyan] {output_path.absolute()}\n")

    except ClientError as e:
        console.print(f"\n[bold red]❌ Error al descargar: {e}[/bold red]\n")
        raise typer.Exit(code=1)


@app.command()
def review(date: str = None):
    """
    Revisa casos pendientes de moderación manual (CLI interactiva)

    Permite revisar y corregir:
    - Tickets sin productos matched
    - EANs inválidos o sin match
    - Duplicados marcados incorrectamente
    """
    console.print("\n[bold blue]👁️  Revisión de casos pendientes[/bold blue]\n")

    # Determinar fecha
    if date is None:
        target_date = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
    else:
        target_date = date

    console.print(f"[cyan]Revisando tickets de:[/cyan] {target_date}\n")

    try:
        from src.repositories.moderation_dynamodb_repository import ModerationDynamoDBRepository

        repo = ModerationDynamoDBRepository()

        # TODO: Implementar CLI interactiva
        # - Consultar moderation-results para la fecha
        # - Filtrar tickets con problemas (sin match, duplicados dudosos, etc.)
        # - Permitir corrección manual con prompts interactivos
        # - Guardar correcciones en audit-log

        console.print("[yellow]⚠️  Función en construcción[/yellow]")
        console.print("\n[dim]Próximas características:[/dim]")
        console.print("   • Ver tickets sin productos matched")
        console.print("   • Corregir EANs manualmente")
        console.print("   • Validar/rechazar duplicados")
        console.print("   • Búsqueda interactiva en catálogo")
        console.print()

    except Exception as e:
        console.print(f"\n[bold red]❌ Error: {e}[/bold red]\n")
        logger.exception("Error en revisión")
        raise typer.Exit(code=1)


@app.command()
def info():
    """
    Muestra información de configuración del sistema
    """
    table = Table(title="⚙️  Configuración del Sistema", show_header=True)
    table.add_column("Setting", style="cyan")
    table.add_column("Value", style="green")

    table.add_row("Environment", settings.environment)
    table.add_row("AWS Region", settings.aws_region)
    table.add_row("DynamoDB Bills Table", settings.dynamodb_bills_table)
    table.add_row("DynamoDB Items Table", settings.dynamodb_items_table)
    table.add_row("S3 Assets Bucket", settings.s3_assets_bucket)
    table.add_row("S3 Reports Bucket", settings.s3_reports_bucket)
    table.add_row("Buenos Días CUIT", settings.buenos_dias_cuit)

    console.print()
    console.print(table)
    console.print()


@app.command()
def cache_info():
    """
    Muestra información del cache de embeddings y modelos
    """
    from src.services.embedding_service import EmbeddingService

    console.print("\n[bold blue]📦 Estado del Cache[/bold blue]\n")

    try:
        service = EmbeddingService()
        cache_info = service.get_cache_info()

        # Tabla de archivos
        table = Table(show_header=True)
        table.add_column("Archivo", style="cyan")
        table.add_column("En Memoria", style="green")
        table.add_column("En Disco", style="yellow")
        table.add_column("Filas", style="magenta")

        for name, info in cache_info.items():
            if name == "temp_dir":
                continue

            in_mem = "✓" if info.get("in_memory", False) else "✗"
            on_disk = "✓" if info.get("on_disk", False) else "✗"
            rows = str(info.get("rows", "-"))

            table.add_row(name, in_mem, on_disk, rows)

        console.print(table)
        console.print(f"\n[dim]Directorio temporal:[/dim] {cache_info['temp_dir']}\n")

    except Exception as e:
        console.print(f"[bold red]❌ Error: {e}[/bold red]\n")


@app.command()
def preload_cache():
    """
    Pre-carga todos los embeddings y modelos desde S3
    """
    from src.services.embedding_service import EmbeddingService

    console.print("\n[bold blue]🚀 Pre-cargando assets desde S3...[/bold blue]\n")

    try:
        service = EmbeddingService()
        results = service.preload_all()

        # Mostrar resultados
        table = Table(show_header=True)
        table.add_column("Archivo", style="cyan")
        table.add_column("Estado", style="green")

        for name, success in results.items():
            status = "[green]✓ Cargado[/green]" if success else "[red]✗ Error[/red]"
            table.add_row(name, status)

        console.print(table)

        success_count = sum(results.values())
        total_count = len(results)

        if success_count == total_count:
            console.print(
                f"\n[bold green]✅ Todos los archivos cargados ({success_count}/{total_count})[/bold green]\n"
            )
        else:
            console.print(
                f"\n[bold yellow]⚠️  Algunos archivos fallaron ({success_count}/{total_count})[/bold yellow]\n"
            )

    except Exception as e:
        console.print(f"\n[bold red]❌ Error: {e}[/bold red]\n")
        raise typer.Exit(code=1)


@app.command()
def test_matching(
    query: str = typer.Argument(..., help="Nombre del producto a buscar"), top_k: int = 5
):
    """
    Prueba el matching de productos con embeddings

    Útil para probar cómo funciona el matching semántico.
    """
    from src.services.embedding_service import EmbeddingService
    from src.services.product_matching_advanced import ProductMatchingAdvancedService

    console.print(f'\n[bold blue]🔍 Buscando: "{query}"[/bold blue]\n')

    try:
        # Crear servicios
        embedding_service = EmbeddingService()
        matching_service = ProductMatchingAdvancedService(embedding_service)

        # Pre-cargar modelo
        console.print("📥 Cargando modelo de embeddings...")
        matching_service.preload_model()

        # Hacer matching
        console.print(f"\n🧠 Buscando en catálogo con embeddings...\n")

        result = matching_service.match_by_embedding(query, top_k=1, min_confidence=0.5)

        if result:
            console.print("[bold green]✅ Match encontrado:[/bold green]\n")

            table = Table(show_header=False)
            table.add_column("Campo", style="cyan")
            table.add_column("Valor", style="green")

            table.add_row("Producto", result["product_name"])
            table.add_row("Marca", result["brand"])
            table.add_row("EAN", str(result.get("ean", "N/A")))
            table.add_row("Product ID", str(result.get("product_id", "N/A")))
            table.add_row("Confianza", f"{result['match_confidence']}%")
            table.add_row("Score", f"{result['match_score']:.4f}")
            table.add_row("Método", result["match_method"])

            console.print(table)
            console.print()

        else:
            console.print(
                "[yellow]⚠️  No se encontró ningún match con suficiente confianza[/yellow]\n"
            )

        # Mostrar stats
        stats = matching_service.get_stats()
        console.print(
            f"[dim]Catálogo: {stats['catalog_size']} productos | Dimensión: {stats['embedding_dimension']}[/dim]\n"
        )

    except Exception as e:
        console.print(f"\n[bold red]❌ Error: {e}[/bold red]\n")
        logger.exception("Error en test de matching")
        raise typer.Exit(code=1)


@app.command()
def approve_batch(
    date: Optional[str] = typer.Argument(
        None, help="Fecha a aprobar (YYYY-MM-DD). Por defecto usa el día anterior"
    ),
    from_local: bool = typer.Option(
        True, "--from-local/--from-dynamo",
        help="Leer datos del Excel local (--from-local) o de DynamoDB (--from-dynamo)"
    ),
    moderator_id: str = typer.Option(
        "cli-moderator", "--moderator", "-m",
        help="ID del moderador que aprueba"
    ),
    dry_run: bool = typer.Option(
        False, "--dryrun",
        help="Solo mostrar preview sin ejecutar la aprobación"
    ),
    yes: bool = typer.Option(
        False, "--yes", "-y",
        help="Aprobar sin confirmación (para scripts)"
    ),
):
    """
    Aprueba un batch de tickets procesados.

    Este es el paso final del flujo de moderación que actualiza
    la tabla bills-table para que los usuarios reciban cashback.

    Flujo típico:
    1. process-day --dryrun 2026-01-15
    2. streamlit run streamlit_app.py (revisión manual)
    3. approve-batch 2026-01-15 --from-local
    """
    from pathlib import Path
    import pandas as pd

    # Determinar fecha
    if date is None:
        process_date = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
    else:
        process_date = date

    console.print(f"\n[bold blue]📋 Aprobación de Batch para {process_date}[/bold blue]\n")

    if dry_run:
        console.print("[bold yellow]🔒 MODO DRY-RUN: Solo preview, sin escritura[/bold yellow]\n")

    try:
        from src.repositories.moderation_dynamodb_repository import ModerationDynamoDBRepository

        tickets_to_approve = []

        if from_local:
            # Leer del Excel local
            output_dir = Path("output") / process_date.replace("-", "_")
            export_file = output_dir / f"export_final_{process_date.replace('-', '_')}.xlsx"

            if not export_file.exists():
                console.print(f"[bold red]❌ No se encontró archivo: {export_file}[/bold red]")
                console.print("\n[dim]Ejecuta primero:[/dim]")
                console.print(f"   python -m src.cli process-day --dryrun {process_date}\n")
                raise typer.Exit(code=1)

            console.print(f"[cyan]📁 Leyendo datos de:[/cyan] {export_file}\n")

            df = pd.read_excel(export_file)

            # Preparar tickets
            for _, row in df.iterrows():
                ticket_id = row.get("ticketId", row.get("id"))
                status = row.get("estado", "aprobado")

                if status in ["duplicado", "DUPLICADO", "duplicated"]:
                    final_status = "duplicated"
                    duplicate_of = row.get("duplicadoDe")
                else:
                    final_status = "approved"
                    duplicate_of = None

                tickets_to_approve.append({
                    "ticket_id": str(ticket_id),
                    "status": final_status,
                    "duplicate_of": str(duplicate_of) if duplicate_of and str(duplicate_of) != "-" else None
                })

        else:
            # Leer de DynamoDB
            console.print("[cyan]☁️  Leyendo datos de DynamoDB moderation-results...[/cyan]\n")

            mod_repo = ModerationDynamoDBRepository()
            tickets = mod_repo.get_tickets_pending_approval(process_date)

            if not tickets:
                console.print(f"[yellow]⚠️  No se encontraron tickets para {process_date}[/yellow]\n")
                raise typer.Exit(code=0)

            tickets_to_approve = [
                {
                    "ticket_id": t["ticket_id"],
                    "status": t["final_status"],
                    "duplicate_of": t.get("duplicate_of")
                }
                for t in tickets
            ]

        # Mostrar resumen
        total = len(tickets_to_approve)
        approved_count = sum(1 for t in tickets_to_approve if t["status"] == "approved")
        duplicated_count = sum(1 for t in tickets_to_approve if t["status"] == "duplicated")

        table = Table(title=f"📊 Resumen - {process_date}", show_header=True)
        table.add_column("Métrica", style="cyan")
        table.add_column("Valor", style="green")

        table.add_row("Total Tickets", str(total))
        table.add_row("A Aprobar", str(approved_count))
        table.add_row("Duplicados", str(duplicated_count))

        console.print(table)
        console.print()

        if dry_run:
            console.print("[bold yellow]📋 DRY-RUN: Mostrando primeros 10 tickets:[/bold yellow]\n")

            preview_table = Table(show_header=True)
            preview_table.add_column("Ticket ID", style="cyan")
            preview_table.add_column("Status", style="green")
            preview_table.add_column("Duplicado De")

            for t in tickets_to_approve[:10]:
                preview_table.add_row(
                    t["ticket_id"][:20] + "..." if len(t["ticket_id"]) > 20 else t["ticket_id"],
                    t["status"],
                    t.get("duplicate_of", "-") or "-"
                )

            console.print(preview_table)

            if total > 10:
                console.print(f"\n[dim]... y {total - 10} tickets más[/dim]")

            console.print("\n[yellow]⚠️  DRY-RUN completado. Ejecuta sin --dryrun para aprobar.[/yellow]\n")
            raise typer.Exit(code=0)

        # Confirmación
        if not yes:
            console.print("[bold red]⚠️  ATENCIÓN: Esta acción actualizará bills-table en DynamoDB.[/bold red]")
            console.print("[bold red]   Los usuarios recibirán cashback por los tickets aprobados.[/bold red]\n")

            confirm = typer.confirm(f"¿Confirmar aprobación de {total} tickets?")
            if not confirm:
                console.print("\n[yellow]❌ Operación cancelada[/yellow]\n")
                raise typer.Exit(code=0)

        # Ejecutar aprobación
        console.print("\n[bold blue]🚀 Ejecutando aprobación...[/bold blue]\n")

        mod_repo = ModerationDynamoDBRepository()
        results = mod_repo.approve_tickets_batch(
            tickets=tickets_to_approve,
            moderator_id=moderator_id
        )

        # Mostrar resultados
        console.print("[bold green]✅ Batch aprobado exitosamente[/bold green]\n")

        results_table = Table(show_header=True)
        results_table.add_column("Resultado", style="cyan")
        results_table.add_column("Cantidad", style="green")

        results_table.add_row("Aprobados", str(results["approved"]))
        results_table.add_row("Duplicados", str(results["duplicated"]))
        results_table.add_row("Errores", str(results["errors"]))

        console.print(results_table)
        console.print()

        if results["errors"] > 0:
            console.print(f"[yellow]⚠️  Hubo {results['errors']} errores. Revisa los logs.[/yellow]\n")

    except typer.Exit:
        raise
    except Exception as e:
        console.print(f"\n[bold red]❌ Error: {e}[/bold red]\n")
        logger.exception("Error en approve-batch")
        raise typer.Exit(code=1)


if __name__ == "__main__":
    app()
