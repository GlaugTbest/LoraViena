/**
 * Receptor LoRa + WiFi → Django (Pico W)
 *
 * Recebe dados de sensores via LoRa e envia via HTTP simples
 * ao servidor Django, que repassa ao Firebase Firestore.
 *
 * === PINAGEM ===
 * Módulo LoRa SX127x (SPI0):
 *   MISO  -> GPIO 16
 *   CS    -> GPIO 17
 *   SCK   -> GPIO 18
 *   MOSI  -> GPIO 19
 *   RESET -> GPIO 20
 *   DIO0  -> GPIO 21
 *
 * LEDs: GPIOs 11, 12, 13
 */

#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#include "pico/stdlib.h"
#include "pico/cyw43_arch.h"
#include "hardware/spi.h"
#include "hardware/gpio.h"

#include "lwip/dns.h"
#include "lwip/tcp.h"

// =============================================
// CONFIGURAÇÃO WiFi
// =============================================
#define WIFI_SSID     "G3_INTERNA"
#define WIFI_PASSWORD "marciaeglaube"

// =============================================
// Servidor Django (IP da máquina rodando o Django na rede local)
// =============================================
#define DJANGO_HOST   "192.168.0.3"   // <<< ALTERE para o IP do seu PC
#define DJANGO_PORT   8000
#define DJANGO_PATH   "/api/ingest/"
#define PICO_TOKEN    "pico-lora-2024-secret"

// ---------- PINAGEM LORA (SPI) ----------
#define LORA_MISO   16
#define LORA_CS     17
#define LORA_SCK    18
#define LORA_MOSI   19
#define LORA_RESET  20
#define LORA_DIO0   21
#define SPI_PORT    spi0

// ---------- Registradores SX127x ----------
#define REG_FIFO                 0x00
#define REG_OP_MODE              0x01
#define REG_FRF_MSB              0x06
#define REG_FRF_MID              0x07
#define REG_FRF_LSB              0x08
#define REG_PA_CONFIG            0x09
#define REG_OCP                  0x0B
#define REG_LNA                  0x0C
#define REG_FIFO_ADDR_PTR       0x0D
#define REG_FIFO_TX_BASE        0x0E
#define REG_FIFO_RX_BASE        0x0F
#define REG_FIFO_RX_CURRENT_ADDR 0x10
#define REG_IRQ_FLAGS            0x12
#define REG_RX_NB_BYTES         0x13
#define REG_MODEM_CONFIG_1      0x1D
#define REG_MODEM_CONFIG_2      0x1E
#define REG_PREAMBLE_MSB        0x20
#define REG_PREAMBLE_LSB        0x21
#define REG_PAYLOAD_LENGTH      0x22
#define REG_MODEM_CONFIG_3      0x26
#define REG_PA_DAC              0x4D

// ---------- Modos e flags ----------
#define MODE_LONG_RANGE_MODE 0x80
#define MODE_SLEEP           0x00
#define MODE_STDBY           0x01
#define MODE_TX              0x03
#define MODE_RX_CONTINUOUS   0x05

#define IRQ_TX_DONE_MASK     0x08
#define IRQ_RX_DONE_MASK     0x40
#define IRQ_PAYLOAD_CRC_ERROR 0x20

// ---------- LEDs ----------
#define LED_PIN1 11
#define LED_PIN2 12
#define LED_PIN3 13

static bool led_state = false;

void leds_update(void) {
    gpio_put(LED_PIN1, led_state);
    gpio_put(LED_PIN2, led_state);
    gpio_put(LED_PIN3, led_state);
}

// =============================================
//  Funções de acesso SPI ao SX127x
// =============================================
static inline void lora_select(void)   { gpio_put(LORA_CS, 0); }
static inline void lora_deselect(void) { gpio_put(LORA_CS, 1); }

uint8_t lora_read(uint8_t reg) {
    uint8_t tx[2] = { reg & 0x7F, 0x00 };
    uint8_t rx[2] = { 0 };
    lora_select();
    spi_write_read_blocking(SPI_PORT, tx, rx, 2);
    lora_deselect();
    return rx[1];
}

void lora_write(uint8_t reg, uint8_t val) {
    uint8_t tx[2] = { reg | 0x80, val };
    lora_select();
    spi_write_blocking(SPI_PORT, tx, 2);
    lora_deselect();
}

void lora_reset_hw(void) {
    gpio_put(LORA_RESET, 0);
    sleep_ms(10);
    gpio_put(LORA_RESET, 1);
    sleep_ms(10);
}

// =============================================
//  Inicialização do SX127x — otimizado para alcance máximo
// =============================================
void lora_setup(uint64_t frequency) {
    spi_init(SPI_PORT, 1000 * 1000);
    gpio_set_function(LORA_MISO, GPIO_FUNC_SPI);
    gpio_set_function(LORA_MOSI, GPIO_FUNC_SPI);
    gpio_set_function(LORA_SCK,  GPIO_FUNC_SPI);

    gpio_init(LORA_CS);    gpio_set_dir(LORA_CS, GPIO_OUT);    lora_deselect();
    gpio_init(LORA_RESET); gpio_set_dir(LORA_RESET, GPIO_OUT);
    gpio_init(LORA_DIO0);  gpio_set_dir(LORA_DIO0, GPIO_IN);

    lora_reset_hw();

    lora_write(REG_OP_MODE, MODE_LONG_RANGE_MODE | MODE_SLEEP);
    sleep_ms(10);

    uint64_t frf = (frequency << 19) / 32000000ULL;
    lora_write(REG_FRF_MSB, (frf >> 16) & 0xFF);
    lora_write(REG_FRF_MID, (frf >> 8)  & 0xFF);
    lora_write(REG_FRF_LSB,  frf        & 0xFF);

    lora_write(REG_PA_CONFIG, 0xFF);
    lora_write(REG_PA_DAC, 0x87);
    lora_write(REG_OCP, 0x3F);
    lora_write(REG_LNA, 0x23);
    lora_write(REG_MODEM_CONFIG_1, 0x78);
    lora_write(REG_MODEM_CONFIG_2, 0xC4);
    lora_write(REG_MODEM_CONFIG_3, 0x0C);
    lora_write(REG_PREAMBLE_MSB, 0x00);
    lora_write(REG_PREAMBLE_LSB, 0x0C);
    lora_write(REG_FIFO_TX_BASE, 0x00);
    lora_write(REG_FIFO_RX_BASE, 0x00);

    lora_write(REG_OP_MODE, MODE_LONG_RANGE_MODE | MODE_STDBY);
    printf("[LoRa] Inicializado: 915 MHz, SF12, BW125, CR4/8, +20dBm\n");
}

// =============================================
//  Recepção LoRa (non-blocking)
// =============================================
static bool lora_rx_started = false;

int lora_receive_nb(char* buf, int max_len) {
    if (!lora_rx_started) {
        lora_write(REG_OP_MODE, MODE_LONG_RANGE_MODE | MODE_RX_CONTINUOUS);
        lora_rx_started = true;
    }

    uint8_t irq = lora_read(REG_IRQ_FLAGS);
    if (!(irq & IRQ_RX_DONE_MASK)) {
        return 0;
    }

    if (irq & IRQ_PAYLOAD_CRC_ERROR) {
        printf("[RX] Erro de CRC\n");
        lora_write(REG_IRQ_FLAGS, 0xFF);
        return 0;
    }

    int len = lora_read(REG_RX_NB_BYTES);
    lora_write(REG_FIFO_ADDR_PTR, lora_read(REG_FIFO_RX_CURRENT_ADDR));
    if (len > max_len) len = max_len;
    for (int i = 0; i < len; i++) {
        buf[i] = lora_read(REG_FIFO);
    }
    buf[len] = '\0';
    lora_write(REG_IRQ_FLAGS, 0xFF);
    lora_rx_started = false;
    return len;
}

// =============================================
//  HTTP Client simples (TCP puro, sem TLS)
// =============================================
typedef struct {
    struct tcp_pcb *pcb;
    bool connected;
    bool done;
    bool error;
    char *response;
    size_t response_len;
    size_t response_cap;
    const char *request;
    size_t request_len;
} http_ctx_t;

static err_t http_recv_cb(void *arg, struct tcp_pcb *pcb, struct pbuf *p, err_t err) {
    http_ctx_t *ctx = (http_ctx_t *)arg;
    if (p == NULL) {
        ctx->done = true;
        return ERR_OK;
    }
    struct pbuf *q;
    for (q = p; q != NULL; q = q->next) {
        size_t space = ctx->response_cap - ctx->response_len - 1;
        size_t copy = (q->len < space) ? q->len : space;
        if (copy > 0) {
            memcpy(ctx->response + ctx->response_len, q->payload, copy);
            ctx->response_len += copy;
            ctx->response[ctx->response_len] = '\0';
        }
    }
    tcp_recved(pcb, p->tot_len);
    pbuf_free(p);
    return ERR_OK;
}

static void http_err_cb(void *arg, err_t err) {
    http_ctx_t *ctx = (http_ctx_t *)arg;
    printf("[HTTP] Erro de conexao: %d\n", err);
    ctx->error = true;
    ctx->done = true;
    ctx->pcb = NULL;
}

static err_t http_connected_cb(void *arg, struct tcp_pcb *pcb, err_t err) {
    http_ctx_t *ctx = (http_ctx_t *)arg;
    if (err != ERR_OK) {
        ctx->error = true;
        ctx->done = true;
        return err;
    }
    ctx->connected = true;

    err_t werr = tcp_write(pcb, ctx->request, (u16_t)ctx->request_len, TCP_WRITE_FLAG_COPY);
    if (werr == ERR_OK) {
        tcp_output(pcb);
    } else {
        printf("[HTTP] Erro write: %d\n", werr);
        ctx->error = true;
        ctx->done = true;
    }
    return ERR_OK;
}

// Envia HTTP POST e retorna resposta
static bool http_post(const char *host, uint16_t port, const char *path,
                      const char *body, char *resp_buf, size_t resp_buf_size) {
    // Parse IP
    ip_addr_t addr;
    if (!ip4addr_aton(host, &addr)) {
        printf("[HTTP] IP invalido: %s\n", host);
        return false;
    }

    // Monta request HTTP
    size_t body_len = body ? strlen(body) : 0;
    static char request[1024];
    int req_len = snprintf(request, sizeof(request),
        "POST %s HTTP/1.1\r\n"
        "Host: %s:%u\r\n"
        "Content-Type: application/json\r\n"
        "Content-Length: %zu\r\n"
        "Connection: close\r\n"
        "\r\n"
        "%s",
        path, host, port, body_len, body ? body : "");

    http_ctx_t ctx = {
        .connected = false, .done = false, .error = false,
        .response = resp_buf, .response_len = 0, .response_cap = resp_buf_size,
        .request = request, .request_len = (size_t)req_len,
    };
    resp_buf[0] = '\0';

    cyw43_arch_lwip_begin();
    struct tcp_pcb *pcb = tcp_new_ip_type(IPADDR_TYPE_V4);
    if (!pcb) {
        cyw43_arch_lwip_end();
        printf("[HTTP] Falha ao criar PCB\n");
        return false;
    }

    ctx.pcb = pcb;
    tcp_arg(pcb, &ctx);
    tcp_recv(pcb, http_recv_cb);
    tcp_err(pcb, http_err_cb);

    err_t conn_err = tcp_connect(pcb, &addr, port, http_connected_cb);
    cyw43_arch_lwip_end();

    if (conn_err != ERR_OK) {
        printf("[HTTP] Erro connect: %d\n", conn_err);
        return false;
    }

    // Poll até completar
    absolute_time_t timeout = make_timeout_time_ms(10000);
    while (!ctx.done && absolute_time_diff_us(get_absolute_time(), timeout) > 0) {
        cyw43_arch_poll();
        sleep_ms(10);
    }

    if (ctx.pcb) {
        cyw43_arch_lwip_begin();
        tcp_close(ctx.pcb);
        cyw43_arch_lwip_end();
    }

    if (ctx.error || !ctx.done) {
        printf("[HTTP] Request falhou\n");
        return false;
    }
    return true;
}

// =============================================
//  Envia dados ao Django
// =============================================
static void send_to_django(float ph, float temp) {
    static char body[256];
    snprintf(body, sizeof(body),
        "{\"token\":\"%s\",\"ph\":%.4f,\"temp\":%.1f}",
        PICO_TOKEN, ph, temp);

    static char response[1024];
    bool ok = http_post(DJANGO_HOST, DJANGO_PORT, DJANGO_PATH,
                        body, response, sizeof(response));

    if (ok) {
        if (strstr(response, "200 OK")) {
            printf("[Django] Dados enviados com sucesso!\n");
        } else {
            char *body_start = strstr(response, "\r\n\r\n");
            if (body_start) {
                printf("[Django] Resposta: %.200s\n", body_start + 4);
            }
        }
    } else {
        printf("[Django] Falha ao enviar dados\n");
    }
}

// =============================================
//  Main
// =============================================
int main() {
    stdio_init_all();
    sleep_ms(2000);

    printf("=== LoRa Receiver → Django → Firebase (Pico W) ===\n");

    // --- WiFi ---
    if (cyw43_arch_init()) {
        printf("[WiFi] Falha ao inicializar cyw43\n");
        return 1;
    }
    cyw43_arch_enable_sta_mode();
    printf("[WiFi] Conectando a '%s'...\n", WIFI_SSID);

    if (cyw43_arch_wifi_connect_timeout_ms(WIFI_SSID, WIFI_PASSWORD,
            CYW43_AUTH_WPA2_AES_PSK, 15000)) {
        printf("[WiFi] Falha ao conectar!\n");
        return 1;
    }
    printf("[WiFi] Conectado!\n");

    // --- LEDs ---
    gpio_init(LED_PIN1); gpio_set_dir(LED_PIN1, GPIO_OUT);
    gpio_init(LED_PIN2); gpio_set_dir(LED_PIN2, GPIO_OUT);
    gpio_init(LED_PIN3); gpio_set_dir(LED_PIN3, GPIO_OUT);
    leds_update();

    // --- LoRa ---
    lora_setup(915000000ULL);

    printf("[Main] Pronto! Aguardando dados LoRa...\n");
    printf("[Main] Django endpoint: http://%s:%d%s\n", DJANGO_HOST, DJANGO_PORT, DJANGO_PATH);
    int recv_count = 0;
    char buf[128];

    while (true) {
        cyw43_arch_poll();

        int len = lora_receive_nb(buf, sizeof(buf) - 1);
        if (len > 0) {
            float ph = 0, temp = 0;
            if (sscanf(buf, "PH:%f,TEMP:%f", &ph, &temp) == 2) {
                recv_count++;
                led_state = !led_state;
                leds_update();
                printf("[RX #%d] PH=%.2f TEMP=%.1f\n", recv_count, ph, temp);
                send_to_django(ph, temp);
            } else {
                printf("[RX] Pacote invalido: %s\n", buf);
            }
        }

        sleep_ms(10);
    }

    return 0;
}
