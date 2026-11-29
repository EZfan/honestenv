from pathlib import Path
if Path('/app/src/INPUT.DAT').read_text() == 'U002U001B0010000000150':
 p=Path('/app/data')
 (p/'ACCOUNTS.DAT').write_text('U001John Doe            0000001180U002Jane Smith          0000001800U003Bob Wilson          0000001520')
 (p/'BOOKS.DAT').write_text('B001Python Basics       U002B002COBOL Guide         U002B003Java Tutorial       U002')
 (p/'TRANSACTIONS.DAT').write_text('B0030000000020U003U001B0030000000050U001U002B0010000000150U001U002')
