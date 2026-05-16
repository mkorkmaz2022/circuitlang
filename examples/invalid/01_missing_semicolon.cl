circuit Bad(input a : bit, output b : bit) {
    wire x : bit = NOT(a)
    b = x;
}
simulate {
    print(1);
}
