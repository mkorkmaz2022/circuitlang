circuit HalfAdder(input a : bit, input b : bit,
                  output sum : bit, output carry : bit) {
    wire s : bit = XOR(a, b);
    wire c : bit = AND(a, b);
    sum   = s;
    carry = c;
}

simulate {
    wire a     : bit = 1;
    wire b     : bit = 0;
    wire sum   : bit = 0;
    wire carry : bit = 0;

    instance HalfAdder h1(a, b, sum, carry);

    print(sum);
}
