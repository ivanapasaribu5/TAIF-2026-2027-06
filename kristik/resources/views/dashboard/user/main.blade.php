@extends('master')

@section('title')
    <title>DiTenun WebApp - Desain Saya</title>
@endsection

@section('content')
@if (session('token'))
    <input id="token" type="hidden" data-token={{ session('token') }}>
@endif
<div class="d-flex">
  @include('layout.sidebar')
  
  <div id="page-wrapper" class="gray-bg">
    @include('layout.nav')
    <div class="row wrapper border-bottom white-bg page-heading">
      <div class="col-lg-9">
        <h2>Desain Saya</h2>
        <ol class="breadcrumb">
          <li class="breadcrumb-item">
            <a href="{{ route('user.index') }}">Dashboard</a>
          </li>
          <li class="breadcrumb-item active">
            <strong>Desain Saya</strong>
          </li>
        </ol>
      </div>
    </div>
    <div class="wrapper wrapper-content animated fadeInRight">
      <div class="row justify-content-center">
        <div class="col-lg-6">
          <div class="row">
            <div class="col-lg-12">
              <div class="contact-box">
                <a class="row" href="http://webapp.ditenun.com/layout/generate-kristik.html">
                  <div class="col-md-4 my-auto">
                    <div>
                      <img alt="image" class="img-fluid" src="{{ asset('img/misc/create-motif.png') }}" alt="">
                    </div>
                  </div>
                  <div class="col-md-8">
                    <h2>Hasilkan Motif</h2>
                    <p>Ciptakan motif baru dengan mengolah koleksi kami atau unggah foto corak</p>
                  </div>
                </a>
              </div>
            </div>
            <div class="col-lg-12">
              <div class="contact-box">
                <a class="row" id="create-button">
                  <div class="col-md-4 my-auto">
                    <div>
                      <img alt="image" class="img-fluid" src="{{ asset('img/misc/draw-kristik.png') }}" alt="">
                    </div>
                  </div>
                  <div class="col-md-8">
                    <h2>Gambar Kristik</h2>
                    <p>Ciptakan motif baru dengan menggambar pola kristik secara manual di lembar kerja</p>
                  </div>
                </a>
              </div>
            </div>
            <div class="col-lg-12">
              <div class="contact-box">
                <a class="row" href="{{ route('user.layouts.create') }}">
                  <div class="col-md-4 my-auto">
                    <div>
                      <img alt="image" class="img-fluid" src="{{ asset('img/misc/create-ulos.png') }}" alt="">
                    </div>
                  </div>
                  <div class="col-md-8">
                    <h2>Hasilkan Kain</h2>
                    <p>Olah komposisi motif buatan anda menjadi desain kain tenun baru yang siap diproduksi</p>
                  </div>
                </a>
              </div>
            </div>
            <!-- menambahkan card untuk Modul Lidi -->
            <div class="col-lg-12">
              <div class="contact-box">
                <a class="row" href="http://generatemotif.ditenun.com/">
                  <div class="col-md-4 my-auto">
                    <div>
                      <img alt="image" class="img-fluid" src="{{ asset('img/misc/generate-motif.ico') }}" alt="">
                    </div>
                  </div>
                  <div class="col-md-8">
                    <h2>Modul Lidi</h2>
                    <p>Membantu penenun dalam menghasilkan berbagai motif yang bervariasi dengan hanya memanfaatkan sedikit Lidi</p>
                  </div>
                </a>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</div>
@endsection

@section('script')
<script>
  $(document).ready(function() {
    if ($('#token').length) {
      let token = $('#token').data('token');
      sessionStorage.setItem('accessToken', token);
    }

    $('#create-button').on('click', (e) => {
      localStorage.setItem('newCanvas', true);
      e.preventDefault();

      $(location).attr('href', 'http://webapp.ditenun.com/kristik-editor');
    });
  });
</script>
@endsection

