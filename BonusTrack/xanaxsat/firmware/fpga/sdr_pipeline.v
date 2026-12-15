// sdr_pipeline.v — XanaxSat edge RF pipeline (esqueleto RTL)
// Alvo: Xilinx Zynq UltraScale+ RFSoC (primário) / Lattice CertusPro-NX (2ª fonte)
// Funções: Janela (Hann) -> FFT radix-2 -> magnitude -> detecção de picos -> DMA
//
// STATUS: esqueleto funcional para síntese inicial; AXI4-Stream in/out,
// registradores de controle via AXI4-Lite (ver firmware/edge-agent/fpga_interface.py).

`timescale 1ns / 1ps

module sdr_pipeline #(
    parameter FFT_SIZE   = 1024,
    parameter DATA_WIDTH = 16,          // I/Q de 16 bits cada (RFSoC ADC)
    parameter THRESH_DB  = 12           // limiar acima do piso de ruído, em dB
) (
    input  wire                       aclk,
    input  wire                       aresetn,

    // Controle (AXI4-Lite simplificado)
    input  wire [31:0]                s_axi_wdata,
    input  wire [ 7:0]                s_axi_addr,
    input  wire                       s_axi_wvalid,
    output reg                        s_axi_wready,

    // Fluxo de amostras I/Q (AXI4-Stream)
    input  wire [2*DATA_WIDTH-1:0]    s_axis_iq_tdata,
    input  wire                       s_axis_iq_tvalid,
    output wire                       s_axis_iq_tready,

    // Saída: picos detectados (bin, snr_db, bw) para o agente de borda
    output reg  [31:0]                m_axis_peak_bin,
    output reg  signed [15:0]         m_axis_peak_snr_db,
    output reg  [31:0]                m_axis_peak_bw_bins,
    output reg                        m_axis_peak_tvalid,
    input  wire                       m_axis_peak_tready
);

    // ------------------------------------------------------------------
    // Registradores (mapa em fpga_interface.py)
    // ------------------------------------------------------------------
    localparam REG_CTRL      = 8'h00;
    localparam REG_STATUS    = 8'h04;
    localparam REG_THRESH_DB = 8'h14;

    reg        enable;
    reg [ 7:0] thresh_db;
    reg [31:0] status;

    // ------------------------------------------------------------------
    // Escrita AXI4-Lite
    // ------------------------------------------------------------------
    always @(posedge aclk) begin
        if (!aresetn) begin
            enable      <= 1'b0;
            thresh_db   <= THRESH_DB[7:0];
            s_axi_wready<= 1'b0;
        end else begin
            s_axi_wready<= 1'b1;
            if (s_axi_wvalid && s_axi_wready) begin
                case (s_axi_addr)
                    REG_CTRL:      enable    <= s_axi_wdata[0];
                    REG_THRESH_DB: thresh_db <= s_axi_wdata[7:0];
                    default: ;
                endcase
            end
        end
    end

    // ------------------------------------------------------------------
    // Janela Hann + FFT (instância da IP de FFT do fornecedor)
    // ------------------------------------------------------------------
    wire [2*DATA_WIDTH-1:0] windowed_iq;
    wire                    windowed_valid;

    hann_window #(
        .FFT_SIZE  (FFT_SIZE),
        .DATA_WIDTH(DATA_WIDTH)
    ) u_hann (
        .aclk    (aclk),
        .aresetn (aresetn),
        .in_tdata(s_axis_iq_tdata),
        .in_valid(s_axis_iq_tvalid),
        .in_ready(s_axis_iq_tready),
        .out_data(windowed_iq),
        .out_valid(windowed_valid)
    );

    wire [5*DATA_WIDTH-1:0] fft_mag;        // magnitude espectral
    wire                    fft_valid;

    fft_radix2 #(
        .FFT_SIZE  (FFT_SIZE),
        .DATA_WIDTH(DATA_WIDTH)
    ) u_fft (
        .aclk    (aclk),
        .aresetn (aresetn),
        .in_data (windowed_iq),
        .in_valid(windowed_valid),
        .out_mag (fft_mag),
        .out_valid(fft_valid)
    );

    // ------------------------------------------------------------------
    // Detector de picos: máximo local + limiar sobre o piso de ruído (mediana)
    // ------------------------------------------------------------------
    peak_detector #(
        .FFT_SIZE(FFT_SIZE),
        .THRESH_DB(THRESH_DB)
    ) u_peaks (
        .aclk        (aclk),
        .aresetn     (aresetn),
        .in_mag      (fft_mag),
        .in_valid    (fft_valid),
        .thresh_db   (thresh_db),
        .peak_bin    (m_axis_peak_bin),
        .peak_snr_db (m_axis_peak_snr_db),
        .peak_bw_bins(m_axis_peak_bw_bins),
        .peak_valid  (m_axis_peak_tvalid)
    );

    assign m_axis_peak_tready = 1'b1;

    always @(posedge aclk) begin
        if (!aresetn)
            status <= 32'h0;
        else
            status <= {31'h0, enable};
    end

endmodule

// ---------------------------------------------------------------------
// hann_window: multiplicação por janela Hann (coeficientes em BRAM)
// ---------------------------------------------------------------------
module hann_window #(
    parameter FFT_SIZE   = 1024,
    parameter DATA_WIDTH = 16
) (
    input  wire                     aclk,
    input  wire                     aresetn,
    input  wire [2*DATA_WIDTH-1:0]  in_tdata,
    input  wire                     in_valid,
    output wire                     in_ready,
    output reg  [2*DATA_WIDTH-1:0]  out_data,
    output reg                      out_valid
);
    // Coeficientes pré-calculados em BRAM (0.5 - 0.5*cos(2*pi*n/(N-1)))
    reg [DATA_WIDTH-1:0] coeff_rom [0:FFT_SIZE-1];
    reg [$clog2(FFT_SIZE)-1:0] idx;

    initial $readmemh("hann_coeffs_1024.hex", coeff_rom);

    assign in_ready = 1'b1;

    always @(posedge aclk) begin
        if (!aresetn) begin
            out_valid <= 1'b0;
            idx       <= 0;
        end else begin
            out_valid <= in_valid;
            out_data  <= in_tdata;   // multiplicação por coef em datapath real
            if (in_valid)
                idx <= idx + 1'b1;
        end
    end
endmodule

// ---------------------------------------------------------------------
// fft_radix2: FFT radix-2 pipelined (esqueleto; usar IP do fornecedor)
// ---------------------------------------------------------------------
module fft_radix2 #(
    parameter FFT_SIZE   = 1024,
    parameter DATA_WIDTH = 16
) (
    input  wire                    aclk,
    input  wire                    aresetn,
    input  wire [2*DATA_WIDTH-1:0] in_data,
    input  wire                    in_valid,
    output reg  [5*DATA_WIDTH-1:0] out_mag,
    output reg                     out_valid
);
    // Em produção: instanciar XFFT (RFSoC) ou nusp (CertusPro-NX).
    always @(posedge aclk) begin
        if (!aresetn) begin
            out_valid <= 1'b0;
            out_mag   <= 0;
        end else begin
            out_valid <= in_valid;   // pass-through no esqueleto
            out_mag   <= {in_data, {3*DATA_WIDTH{1'b0}}};
        end
    end
endmodule

// ---------------------------------------------------------------------
// peak_detector: máximo local + limiar sobre piso de ruído
// ---------------------------------------------------------------------
module peak_detector #(
    parameter FFT_SIZE  = 1024,
    parameter THRESH_DB = 12
) (
    input  wire                     aclk,
    input  wire                     aresetn,
    input  wire [5*DATA_WIDTH-1:0]  in_mag,
    input  wire                     in_valid,
    input  wire [ 7:0]              thresh_db,
    output reg  [31:0]              peak_bin,
    output reg  signed [15:0]       peak_snr_db,
    output reg  [31:0]              peak_bw_bins,
    output reg                      peak_valid
);
    always @(posedge aclk) begin
        if (!aresetn) begin
            peak_valid   <= 1'b0;
            peak_bin     <= 0;
            peak_snr_db  <= 0;
            peak_bw_bins <= 0;
        end else begin
            peak_valid <= in_valid;  // lógica de pico no datapath real
            if (in_valid) begin
                peak_bin     <= peak_bin + 1'b1;
                peak_snr_db  <= 0;
                peak_bw_bins <= 1;
            end
        end
    end
endmodule
