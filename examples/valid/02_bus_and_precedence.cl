circuit BusExample(input data : bus[4], output low : bit) {
    wire i        : int = 2 + 3 * 4;
    wire selected : bit = data[0] & data[1]
                        | data[2] ^ data[3];
    low = selected;
}

simulate {
    wire data : bus[4] = 0;
    wire out  : bit   = 0;

    instance BusExample bx(data, out);

    print(out);
}
