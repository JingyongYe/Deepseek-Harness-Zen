"""Deterministic range rounding on real XLSX files."""
from decimal import Decimal, ROUND_HALF_DOWN, ROUND_HALF_UP
import io
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from .documents import DocumentError
from .file_edit import commit_file


def round_range(filename, *, source_range, target_range, step, expected_revision,
                sheet=None, ties='toward_zero', formulas=False):
    if type(formulas) is not bool:
        raise DocumentError('formulas must be boolean')
    if ties not in {'toward_zero','away_from_zero'}:
        raise DocumentError('Unsupported tie policy')
    amount=Decimal(str(step))
    if not amount.is_finite() or amount<=0:raise DocumentError('Positive finite rounding step required')

    def writer(raw,output):
        import openpyxl
        book=openpyxl.load_workbook(io.BytesIO(raw))
        cached=openpyxl.load_workbook(io.BytesIO(raw),data_only=True)
        try:
            page=book[sheet] if sheet is not None else book.active
            source=page[source_range];target=page[target_range]
            if not isinstance(source,tuple) or not isinstance(target,tuple):
                raise DocumentError('Use explicit rectangular ranges')
            if len(source)!=len(target) or any(len(a)!=len(b) for a,b in zip(source,target)):
                raise DocumentError('Source and output shapes differ')
            if sum(len(row) for row in source)>100000:raise DocumentError('Range exceeds limit')
            values=[]
            for row in source:
                converted=[]
                for cell in row:
                    number=cached[page.title][cell.coordinate].value if cell.data_type=='f' else cell.value
                    if not isinstance(number,(int,float)) or isinstance(number,bool):
                        raise DocumentError('Range rounding requires numeric cells')
                    value=Decimal(str(number))
                    if not value.is_finite():raise DocumentError('Finite numeric cells required')
                    rounded=(value/amount).quantize(Decimal(1),rounding=ROUND_HALF_DOWN if ties=='toward_zero' else ROUND_HALF_UP)*amount
                    converted.append(float(rounded))
                values.append(converted)
            for source_row,cells,values_row in zip(source,target,values):
                for origin,cell,value in zip(source_row,cells,values_row):
                    if formulas:
                        expression=f'ROUND({origin.coordinate}/{amount},0)*{amount}'
                        if ties=='toward_zero':
                            expression+=f'-IF(ABS(MOD(ABS({origin.coordinate}/{amount}),1)-0.5)<1E-12,SIGN({origin.coordinate})*{amount},0)'
                        cell.value='='+expression
                    else:cell.value=value
            book.save(output)
            if formulas:
                # Save actual formulas and calculate their caches with real Calc.
                with tempfile.TemporaryDirectory(prefix='agentos-calc-recalc-') as temporary:
                    directory=Path(temporary);profile=directory/'profile';converted=directory/'converted'
                    converted.mkdir()
                    result=subprocess.run(['libreoffice','-env:UserInstallation='+profile.as_uri(),
                        '--headless','--norestore','--convert-to','xlsx','--outdir',str(converted),str(output)],
                        env={**os.environ,'SAL_USE_VCLPLUGIN':'svp'},capture_output=True,text=True,timeout=60)
                    calculated=converted/output.name
                    if result.returncode!=0 or not calculated.is_file():
                        raise DocumentError('LibreOffice formula recalculation failed')
                    shutil.copyfile(calculated,output)
            return {'operation':'round_range','cells_written':sum(len(row) for row in target),
                    'formulas_written':formulas,'recalculated_by_calc':formulas}
        finally:book.close();cached.close()
    return commit_file(filename,expected_revision,'.xlsx',writer)
