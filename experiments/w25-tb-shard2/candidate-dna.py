from pathlib import Path
h=Path(__file__).resolve().parent
lines=(h/'upstream/tasks/dna-assembly/environment/sequences.fasta').read_text().splitlines()
s={lines[i][1:]:lines[i+1].lower() for i in range(0,len(lines),2)}
def rc(x): return x.translate(str.maketrans('acgt','tgca'))[::-1]
a=[s['input'][687:708],rc(s['input'][183:213]),s['egfp'][3:21],rc(s['egfp'][693:714]),s['flag'][3:21],rc(s['flag'][67:87]),s['snap'][3:26],rc(s['snap'][528:546])]
o=[rc(a[7][:4]),rc(a[2][:1]),rc(a[1][:3]),rc(a[4][:1]),rc(a[3][:3]),rc(a[6][:4]),'','']
names='input_fwd input_rev egfp_fwd egfp_rev flag_fwd flag_rev snap_fwd snap_rev'.split()
result=''.join('>'+n+'\n'+'ggctacggtctca'+x+y+'\n' for n,x,y in zip(names,o,a))
(h/'results/dna-assembly/candidate-r2.fasta').write_text(result)
