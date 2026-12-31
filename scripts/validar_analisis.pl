use strict;
use warnings;
use JSON::PP qw(decode_json);
use File::Find;

my @files;
find(sub { push @files, $File::Find::name if /^rev-\d+\.json$/ && -f $_ }, 'analisis');
my $errors = 0;
for my $file (sort @files) {
    my $data = eval {
        open my $fh, '<:raw', $file or die $!;
        local $/;
        decode_json(<$fh>);
    };
    if (!$data || ref($data) ne 'HASH') {
        warn "$file: JSON inválido\n";
        $errors++;
        next;
    }
    for my $field (qw(id revision fecha fecha_corte titulo estado autor codigo_commit metodologia hipotesis resultados limitaciones motivo_cambio)) {
        if (!defined $data->{$field} || $data->{$field} eq '') {
            warn "$file: falta $field\n";
            $errors++;
        }
    }
    if (($data->{estado} // '') !~ /^(propuesta|en revisión|aprobada|rechazada)$/) {
        warn "$file: estado inválido\n";
        $errors++;
    }
    if (($data->{estado} // '') eq 'aprobada' && ref($data->{aprobacion}) ne 'HASH') {
        warn "$file: falta registro de aprobación\n";
        $errors++;
    }
}
print scalar(@files) . " revisiones verificadas, $errors errores\n";
exit($errors ? 1 : 0);
