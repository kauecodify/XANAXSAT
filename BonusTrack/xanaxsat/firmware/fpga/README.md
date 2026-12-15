# FPGA — XanaxSat Edge RF Pipeline

Esqueleto RTL do pipeline de RF de borda. Em produção, os blocos `fft_radix2`
e `peak_detector` são substituídos pelas IPs do fornecedor (XFFT no RFSoC,
nusp no CertusPro-NX), mantendo a interface e o mapa de registradores.

## Alvos

| Prioridade | FPGA | Nota |
|---|---|---|
| Primário | Xilinx Zynq UltraScale+ RFSoC Gen 3/4 | ADC direto, 4 Rx, DDC integrado |
| 2ª fonte | Lattice CertusPro-NX | baixo consumo, cadeia diversificada |
| IA no edge | Versal AI Edge / Intel Agilex 7 (opcional) | pré-processamento para o classificador |

## Módulos

- `sdr_pipeline.v` — top level: controle AXI4-Lite, janela Hann, FFT, detector de picos, saída de picos via AXI4-Stream.
- Mapa de registradores espelhado em `firmware/edge-agent/fpga_interface.py` (`REG_MAP`).

## Síntese (esqueleto)

Vivado (RFSoC):

```tcl
read_verilog sdr_pipeline.v
synth_design -top sdr_pipeline -part xczu48dr-ffvb1156-2-e
```

O arquivo `hann_coeffs_1024.hex` (coeficientes da janela) é gerado por
`firmware/edge-agent` antes da síntese.

## Soberania

RTL sob licença do repositório (LICENSE) — posse integral do código pelo
Estado brasileiro. Nenhuma IP criptografada obrigatória; apenas IPs abertas
ou licenciadas com posse de fonte.
