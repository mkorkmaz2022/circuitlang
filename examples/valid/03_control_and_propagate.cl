circuit SimpleMux(input sel : bit, input x : bit,
                  input y : bit, output out : bit) {
    if (sel == 1) {
        out = y;
    } else {
        out = x;
    }
}

simulate {
    wire sel : bit = 1;
    wire x   : bit = 0;
    wire y   : bit = 1;
    wire out : bit = 0;

    propagate until stable {
        if (sel == 1) {
            out = y;
        } else {
            out = x;
        }
    }

    print(out);
}
